# Remote control UI: design system

How the three pages look and move. What each page shows in each state is fixed in [remote-ui-structure.md](remote-ui-structure.md); this document is the visual and motion design on top of it.

The reference build is three self-contained pages (`phone.html`, `board.html`, `operator.html`) that run in fixture mode only. They are organised as `render(snapshot, ageMs)` plus separate interaction code, so the live pages can keep the markup, CSS and render function and swap the fixture driver for a WebSocket.

## Concept

**Ducks, bread and denim.** Every effect is a duck. You pay in bread. The room is a piece of indigo denim with amber topstitching, and everything you read sits on a cream linen patch sewn onto it.

- The warmth is hand-made: stitched edges, patches, a thread that is unpicked as time runs out, a pond sewn into the denim round the QR code. The look is inspired by camhack.org's craft feel and deliberately not a copy of it: the ground is indigo denim (not knitted green), the action colour is bread gold (not lime), and the motifs are our own (bread slices, duck footprints, amber topstitch and copper jeans rivets, a pond patch, a launch console). There is no embroidery hoop, no wood and no clasp anywhere.
- The theme is "out of sync", so decoration may be off its register: the DuckOS wordmark has slipped off its stitched outline, the ducks never bob in step. Information is never off register. Text is crisp, aligned, and always on a solid plate.
- One thing breaks the cosy world on purpose: `rm -rf /` is a cartoon Cold War launch console in olive drab and steel, guarded by a duck general.

## The cast

All ducks are original characters drawn as inline SVG by one function (`duckSvg` in the pages) from one chibi base: a round head about as big as the body, two big eyes with highlights, a small bill, rosy cheeks, one soft outline colour (`#2a2450`). A species only changes colours, markings and one prop that tells the joke.

| Effect id | Duck | The joke | How it moves |
|---|---|---|---|
| `input.key_lag` | Pekin in a nightcap | Half asleep over a tiny keyboard | Sleepy eyelids, Zs float up |
| `input.key_shift` | Wood duck | Juggles letter tiles A, B, C | Tiles hop in turn |
| `input.mouse_lag` | Eider | Drags a mouse on a cord | The mouse follows late, a sweat drop falls |
| `input.mouse_mirror` | Mandarin | Admires itself in a hand mirror | Mirror tilts, hearts rise |
| `input.stale_click` | Old Muscovy with glasses and a cane | Its clicks land late | The cane taps, the click mark appears afterwards |
| `input.drunk_cursor` | Teal | Sees stars | Spiral eyes turn, stars orbit, the body sways |
| `input.layout_drift` | Shoveler with a slate-blue head, a white face crescent and a speckled tan body | Scoops keycaps off the board | Q, W and E drift away |
| `input.backspace_betrayal` | Ruddy duck in a bandit mask | Makes off with the backspace key | Looks back over its shoulder, the key swings |
| `window.drift` | Rubber duck | Rides an app window out to sea | Duck and window drift, waves run |
| `display.freeze` | Long-tailed duck in an ice cube | Frozen solid in a scarf | Does not bob; only the eyes move, with a shiver now and then |
| `display.cursor_lag` | Mother duck and duckling | The duckling cannot keep up | The duckling bobs 0.45 s behind |
| `display.cursor_mirror` | Tufted duck and its negative | Either side of a mirror line, arrow on the wrong side | The twin bobs half a second late |
| `app.stutter` | Mallard with hiccups | HIC! | Two quick hops, then a rest; a ghost outline shows the stuck frame |
| any other id | Cream duck with a question mark | Unknown effect | Plain bob |
| `terminal.fake_rm` | Not a duck: the launch console, with the duck general | Doomsday | See "The launch console" |

Species are told apart by colour first and prop second. Only two heads are green: the Mallard (plain, yellow bill) and the Wood duck (crest, red bill and eyes, white lines). Give a new duck a head colour the cast does not have yet.

Supporting cast: a duckling (the player's avatar, the challenge's current beat), a happy duckling (RESYNCED, good toasts), a grumpy duck holding its own plug (desktop offline), an aviator duck that carries the board's announcement, and any species asleep (`mood: "sleep"`) for the held screen.

## Tokens

| Token | Hex | Used for |
|---|---|---|
| `--denim` | `#26346e` | The ground. Twill lines `#2b3a7a` and sashiko crosses `#3a4c96` on it |
| `--denim-deep` | `#1a2452` | Pinned header and dock, dark chips, the round card |
| `--denim-hi` | `#34468f` | Hairlines on denim |
| `--stitch` | `#f5b23a` | Amber topstitch: dividers, dashed frames, feed bullets |
| `--peri` | `#bcc6f0` | Quiet labels on denim |
| `--linen` | `#fff6e4` | Cards, the banner, light text on denim |
| `--linen-shade` | `#f1e5c8` | Blocked buttons, info boxes |
| `--linen-edge`, `--thread` | `#d8c69c`, `#cdb78a` | Card edge, dashed stitching on linen |
| `--ink` | `#1d2452` | All text on linen and on tints |
| `--ink-soft` | `#4b5279` | Secondary text on linen |
| `--bread` | `#f8b840` | The one action colour: buy, Fire, prices, the credits number |
| `--crust`, `--crumb` | `#b4661d`, `#ffe2a0` | Button edge, bread slices |
| `--mint`, `--mint-deep` | `#86e3c7`, `#157a61` | Running (ON), Re-sync, RESYNCED |
| `--sky` | `#b7dbff` | Cooling down, audience paused |
| `--lilac` | `#d2c5ff` | Cap reached (full), held |
| `--butter` | `#ffe690` | Rehearsal (test mode), operator HELD bar |
| `--coral`, `--coral-soft` | `#ff6b5e`, `#ffc9c0` | Offset shadow of the wordmark, the "just now" tag; refusals, offline, OUT OF SYNC |
| `--red`, `--red-deep` | `#c8281e`, `#8a1812` | STOP ALL on the operator panel, and nothing else |
| `--olive`, `--olive-deep` | `#59633a`, `#3b4324` | The launch console |
| `--steel`, `--steel-deep` | `#9aa4a9`, `#30363b` | Console panel and rivets |
| `--hazard`, `--soot` | `#f7c61d`, `#17170f` | Hazard striping, the countdown display, the trefoil inset |
| `--stencil` | `#f6efcf` | Stencilled text on olive |
| launch red | `#d3261c` | The launch button and the LAUNCH plate |
| cap plastic | `#cfeeff` at 13% (34% when open), white edges | The clear cap over the launch button |
| padlock | brass `#f3c23a`, steel `#e3e8ec`, soot outline | The padlock on the cap's hasp |

Duck card tints (art panel behind each duck): `#cfe6ff`, `#d9dcff`, `#ffd9e4`, `#c9f1e2`, `#ffefb5`, `#e3dbff`, `#ffdcc7`, `#d6f2b0`.

### Measured contrast

WCAG ratios computed from the hex values. Body text needs 4.5:1, large text 3:1.

| Text | On | Ratio |
|---|---|---|
| linen | denim / denim-deep | 10.9 / 13.8 |
| peri | denim / denim-deep | 6.9 / 8.8 |
| bread | denim / denim-deep | 6.6 / 8.4 |
| ink | linen / linen-shade | 13.7 / 11.8 |
| ink-soft | linen / linen-shade | 7.0 / 6.0 |
| ink | bread | 8.4 |
| ink | mint / sky / lilac / butter | 9.7 / 10.2 / 9.2 / 11.9 |
| ink | coral-soft / coral | 10.1 / 5.3 |
| ink-soft | mint / coral-soft | 5.0 / 5.2 |
| ink | lightest and darkest card tint | 11.0 to 12.0 |
| white | red (STOP ALL) | 5.6 |
| white | launch red (LAUNCH plate) | 5.2 |
| soot | hazard (hazard plates, the console's "flip to open" hint and plate) | 11.2 |
| hazard | soot (doomsday countdown) | 11.2 |
| stencil | olive gradient, top `#5e693d` to bottom `#59633a` | 5.1 to 5.6 |
| stencil | the ПУСК plate `#4d5632` | 6.8 |
| stencil (doomsday by-line and the name in it, 36 px, the name bold) | olive gradient, top to bottom | 5.1 to 5.6 |
| soot trefoil | its yellow inset `#ffd21f` | 12.4 |
| `#3b2c0a` | brass plate `#d8b24a` | 6.7 |
| twill, crosses | denim | 1.1, 1.5 (texture only, never behind small text) |

Blocked buttons keep full-contrast ink on a shaded fill. Nothing is greyed out.

## Type

One family: **Fredoka** (variable, weight 300 to 700, width 75% to 125%), with the system stack as fallback. The font is inside each page: `build.py` writes a Latin subset (`_src/Fredoka-latin.woff2`, 64 KB, both axes kept, made by `_src/subset_font.py`) into the `@font-face` as a base64 data URI, so a page is still one file and asks the server for no font. Only `src` differs from the usual rule: `@font-face { font-family: "Fredoka"; src: url("data:font/woff2;base64,...") format("woff2"); font-weight: 300 700; font-stretch: 75% 125%; font-display: block; }`. This needs the structure spec's "no web fonts" line amended to allow an embedded font (see Wiring notes); without the font the pages fall back to the system stack and nothing clips. Monospace (`ui-monospace`, Menlo, Consolas, DejaVu Sans Mono) is for `rm -rf /` and the join address. Cyrillic on the console renders in DejaVu Sans or any fallback, always as SVG text with `textLength`, so its width never depends on the font. Every changing number uses tabular figures.

| Page | Role | Size / weight |
|---|---|---|
| Phone | Credits number (the biggest number on the screen) | 38 / 700 |
| Phone | Button price or state word | 21 / 700 |
| Phone | Re-sync, its price | 18.5 / 700, 21 / 700 |
| Phone | Nickname | 18 / 700 (17 under 370 px) |
| Phone | Card name | 15.5 / 600 (width 90% under 370 px) |
| Phone | Room line, toast | 15.5 / 600 |
| Phone | Group header, its price | 15 / 600, 16.5 / 700 |
| Phone | Card copy, button second word, feed, tips | 13.5 to 14.5 |
| Phone | Smallest text (duration chip, "You are", "credits") | 12.5 to 13 / 600 |
| Phone | Console hint "flip to open" (repeated at 14 px on the plate below it) | 12 / 700 (11 under 370 px) |
| Board | Wordmark (DuckOS, "uck" at 0.28 of it) | 100 (Live), 300 (Join) |
| Board | Effect name in a row | 35% of the row height, 38 to 76 / 700 |
| Board | Seconds in a row | 60% of the row height, 60 to 128 / 700 |
| Board | "by" line in a row | 17% of the row height, never under 30. In the worst case it sits beside the name at 32 |
| Board | Rehearsal chip | 44 / 700, sub-line 22 / 600 |
| Board | Empty state headline, its line | 13% of the box, 60 to 104 / 700; 30 to 46 |
| Board | Beat caption ("beat 5 of 8") | 32 / 600 |
| Board | Announcement | 54 / 600 (40 on two lines, never under 34) |
| Board | Challenge title, result | 78, 112 / 700 |
| Board | Score number, its two lines | 104 / 700, 32 |
| Board | Doomsday name, countdown | 86 mono, 124 / 700 |
| Board | Round: label, "Next troll in", seconds | 30, 46, 112 |
| Board | Join address | 66 mono (Join), 42 mono (Live) |
| Board | Pills, feed | 32, 27 |
| Operator | STOP ALL | 38 / 700 |
| Operator | HELD title, Resume while held | 26 / 700, 23 / 700 |
| Operator | Buttons, row names, time left | 17 / 700, 17 / 700, 16.5 / 700 |
| Operator | Meta, log | 14 to 14.5 |

Text that must stay on one line (board names, the challenge title, the announcement, the address) goes through `fitText`, which shrinks it to a floor instead of clipping when a wider fallback font is in use.

## Bread

Credits are shown as bread. The server still speaks credits; only the display changes.

- 10 credits = 1 bread. Prices read 2, 4 and 8 bread; Re-sync costs 3.
- The **Bread meter** is a sliced loaf of 10 slices. A full slice is cream with a crust edge; the slice being earned fills from the left (width transition, 1 s linear, so it is one smooth fill at 1 credit a second); an empty slice is a dark outline.
- The exact credits number sits beside the loaf in bread gold. It is the biggest number on the phone.
- A price is the bread icon and a number. "Too expensive" adds the wait in words: `8` and "ready in 30 s" (a bare "8 in 30 s" read as a rate).
- Toasts stay truthful and use the same word the page uses: "Not enough bread yet".

## The card grid and the dock (phone)

Lists were hard to scan, so the phone is a grid of compact cards with a pinned dock.

- **Columns:** 2 from 320 px, 3 from 540 px (a phone on its side, tablets up to 1024 px), 4 from 1100 px. Breakpoints are container queries on `#app`, not media queries.
- **Groups:** cheapest first, one slim header per price: mini slices, "4 bread", a stitched rule, then the tier as intensity (three pips and the word Mild, Tricky or Chaos). In test mode there are no prices, so the header leads with the word (Mild, Tricky, Chaos) and "free" stays on the buttons.
- **A card** (linen patch, 16 px radius, 6 px padding, 8 px gaps) holds, top to bottom:
  1. The art: a tinted panel 76 px tall (80 px from 370 px wide) with the duck standing on its bottom edge. Three pips top left and the duration chip ("15 s") bottom left carry the tier and the duration without a line of text.
  2. The name.
  3. One short line of copy (see the table below).
  4. One full-width button, at least 44 px tall, showing the bread price or the state.
- **An odd card out** would leave a hole at the end of a group. A quiet tip fills it (dashed stitch outline, no fill): "1 bread = 10 credits. You earn 1 credit a second.", "Re-sync ends the oldest effect for 3 bread.", "Only 3 effects can run at once." A tip is one cell wide and never spans; with three columns any other empty cell stays empty.
- **The launch console** is the last item of its price group and always spans the full width. Its button sits under a padlocked clear cap (see "The launch console"). A small trefoil chip in the header scrolls to it; the chip is always at full contrast.
- **Pinned top** (54 px): avatar, "You are" and the nickname, the room chip ("2 of 3 on" with one dot per slot), the jump chip. A coloured line appears under it only when buying is blocked. The longest nickname the server makes ("Patient Wombat") is never cut: the avatar hides under 390 px and the slot dots under 370 px. The words in the chip always stay.
- **Pinned dock** (about 126 px): the credits number, the Bread meter, and Re-sync across the full width with its reason and its price. From 540 px the meter and Re-sync share one row.
- **A phone on its side** (`max-height: 480px`): the pinned top shrinks to 38 px (no "You are" label, a smaller avatar) and the dock to one 56 px row, so at 844 x 390 a whole row of three cards shows between them. Both stay pinned, because the structure spec wants the nickname, the room state and the credits always visible.
- **Result:** at 390 x 844 five complete cards are above the dock (the list design showed two and a half); at 320 x 640, three (was one). The longest names ("Backspace betrayal", "Wrong-side cursor", "Off-by-one keys") fit on one line at 320 px in Fredoka and wrap to two with a wider fallback. Measured in real 320, 360, 370, 375, 390 and 430 px frames (`work/measure.html`): two columns, every name and copy line on one line, every button 44 px.

### Short copy

The phone shows these instead of the manifest descriptions. An unknown id uses the first five words of its description.

| Effect id | Copy |
|---|---|
| `input.key_lag` | Keys arrive late |
| `input.key_shift` | Type a, get b |
| `input.mouse_lag` | Pointer lags behind |
| `input.mouse_mirror` | Left is right |
| `input.stale_click` | Clicks land late |
| `input.drunk_cursor` | Pointer wobbles about |
| `input.layout_drift` | Keyboard turns Dvorak |
| `input.backspace_betrayal` | Backspace retypes |
| `window.drift` | Window floats off |
| `display.freeze` | Screen freezes |
| `display.cursor_lag` | Arrow trails behind |
| `display.cursor_mirror` | Arrow on the wrong side |
| `app.stutter` | App keeps freezing |
| `terminal.fake_rm` | Deletes everything |

## Components

### Buy button (duck cards and the console plate)

One function, `buyState`, decides every button, in this order. The console uses the same function, so its price, cooldown and room limit can never drift from the ducks', and its padlock is shut exactly when a duck's button would be blocked.

| State | Shows | Look | A tap |
|---|---|---|---|
| Running | `ON` and `12 s left` or `until stopped` | Mint fill, mint ring round the card, a mint thread along the bottom of the art | Explains ("already running"), sends nothing |
| Blocked by room | `held`, `paused`, `offline` or `wait`, and `hold on` | Shaded linen, dashed edge | Explains, sends nothing |
| Cooling down | `6 s` and `cooling` | Sky fill, dashed edge | Explains, sends nothing |
| Cap reached | `full` and `3 of 3` | Lilac fill, dashed edge | Explains, sends nothing |
| Test mode | `free` | Bread gold | Buys |
| Too expensive | bread price and `ready in 30 s` | Shaded linen, dashed edge, dimmed bread icon | Explains, wobbles the meter, sends nothing |
| Affordable | bread price | Bread gold with a crust edge | Buys |

Blocked buttons use `aria-disabled`, not `disabled`, so a tap can still be answered with the reason. The `aria-label` carries the name, the price and the state.

### Re-sync

Full-width in the dock. Active: mint, "end the oldest effect", price chip. Off: denim with a dashed edge and the reason in words: "nothing is running", "ready in 18 s", "held, hold on", "offline, hold on", "not connected". Test mode shows "free".

### Room chip, room line, banners (phone)

- Chip: one dot per slot (coral when taken) and the count with a word, never a bare "2 of 3": "2 of 3 running" from 430 px, "2 of 3 on" below. At the cap it is lilac and reads "3 of 3: full" ("3 of 3 full" below 430 px). When buying is blocked it turns into one word: Stopped, Paused, Offline, Connecting, Reconnecting.
- Room line, only when blocked: lilac "Everything is stopped for a moment.", sky "The operator has paused the audience.", coral "The desktop is offline. Hold on.", shaded "Connecting to the room..." or "Reconnecting...".
- Rehearsal: butter with a dashed ink border, "REHEARSAL: everything is free and stays on until stopped".
- Round: a linen strip, "Round on: a new troll every 30 s, next in 12 s".
- Challenge: a strip with the target's duck. Running: "The volunteer is fighting back against Drifting window." Passed: mint, RESYNCED, the score. Failed: coral, OUT OF SYNC, the score and the penalty. Lost: "The resync challenge got lost. The volunteer can try again."

### Toast (phone)

A single line that slides down over the pinned header, with a small duck. It never covers a card. Coral for refusals, mint for success. 2.4 s, or pinned when a fixture carries `toast`. Wording: the `WHY` table in `phone.html` maps every result code; a successful buy says "Quack! It is on. Watch the board." and a successful re-sync says "Back in sync: the oldest effect is gone."

### Pills (board and operator)

Rounded, one line. Linen for facts ("64 phones"), dark with a mint dot for "Desktop online", coral with a monitor icon and capitals for "DESKTOP OFFLINE", mint for "Round on". The lilac note says "Paused for a moment" when held and "Buying is paused" when the audience is paused: two states, two phrases. TEST MODE on the operator panel is butter with a dashed ink border.

The board's **REHEARSAL chip** is not a pill. It is the largest chip on the stage (84 px tall, the word at 44 px, "free, stays on until stopped" at 22 px underneath, butter with a dashed ink border) and it sits directly beside the wordmark, with the dashed butter frame round the whole stage. Nobody should be able to present in rehearsal without seeing it.

### Feed lines

Every feed line goes through `feedText()` before it is shown: the board's feed and announcement, the phone's Recent list and the operator's log. It does two things. The server's "RESYNC ATTEMPT on DRIFTING WINDOW: tap Space on the beat!" is cut at the colon and shown as "Resync attempt on Drifting window", because the instruction is for the volunteer only and the beat reaches every other screen late. And a number stays with its unit ("15 s", "183 ms", "until stopped" use a non-breaking space), so a line never breaks as "(15 / s)".

### Countdown thread

A bar drawn as twisted amber thread on a dashed guide line. It is unpicked from the right as time runs out (`--frac`, 0 to 1). On the board a sewing needle sits at the working end. "until stopped" (more than 300 s left) is a full thread with no needle, next to a loop icon and the two words; there is never a countdown above 300 s.

### Announcement (board)

A linen banner with a swallow tail, a stitched edge and a coral "just now" tag, towed by the aviator duck on a cord. The effect name is picked out of the server's text with a bread-gold mark (mint for calm lines such as "ended", black and hazard yellow for `rm -rf /`). One line at 54 px, two lines at 40 px when the text is long. It flies in, holds about 3 s, flies off, and only then does the line join the feed. A feed line that was already there when the board connected is never announced. The resync line is never announced while the challenge panel is up, and wherever it does appear it has been through `feedText()` (see "Feed lines"), so no screen but the desktop ever says "tap Space on the beat".

### QR block

Plain dark modules on white with the full quiet zone, never tinted, rotated, clipped or animated, and nothing ever passes over it. Live: 300 px on a linen card with "Scan to join, or open" and the address in monospace. Join: 820 px (76% of the height; the modules alone are 621 px) inside the pond patch, with the address on a linen label that overlaps only the patch's stream and hem, never the code.

### The launch console (`rm -rf /`)

A deliberate cartoon Cold War reference: an olive drab card with hazard striping and rivets, and a steel panel with two analogue gauges (a big one and a small one, their needles out of step), two toggle switches under red flip-up guards, an orange alarm beacon, a key switch labelled КЛЮЧ (key), a stencilled ПУСК (launch) plate over the key column, and the big red launch button in a hazard-striped well. The button face carries the **radiation trefoil**: black on a yellow inset, drawn as geometry (`trefoilD`: a centre disc of radius R/5 and three 60 degree blades from 1.5 R/5 to R, one pointing straight down). It is never an emoji or a font glyph, and it is always at full contrast: nothing dims it, in any state. Beside the panel, on the phone card and on the board's doomsday panel alike, are a brass plate reading ПЕРИМЕТР (the "Dead Hand" system) and a hazard plate reading ОПАСНО (danger). A duck general in an ushanka and greatcoat stands by the panel and points at the button. There are no state emblems anywhere: no star, no hammer and sickle, no flag. The hat badge is a plain brass oval.

#### The cap and the padlock

The launch button sits under a **square clear plastic cap**, like a real switch guard: a rounded square with a raised top face, white edge highlights, a 13% blue tint and a soft reflection in one corner (off the trefoil), so the red button and its symbol stay crisp through it. The cap is hinged along its top edge. On its bottom (front) edge is a steel **hasp** tab that drops over a staple on the panel, and a brass **padlock** goes through the staple.

The padlock is the lock state. It is shut whenever `rm -rf /` cannot be bought and hangs open whenever it can. The button under the cap is never dimmed: the padlock and the plate carry the state, and the plate says why in the same words as any duck card.

| State (class on the card) | When | Padlock | Cap | Key | Beacon and gauges | Button | Plate (the real `<button>`) |
|---|---|---|---|---|---|---|---|
| Locked (`locked`) | Cannot be bought: too dear, cooling, cap of running effects reached, held, paused, offline, not connected | Shut, hanging straight | Down | Out | Still, dim; needles parked | Up, full contrast under the cap | The duck-card words: `8` "ready in 30 s", `12 s` "cooling", `full` "3 of 3", `held` / `paused` / `offline` "hold on" |
| Unlocked (`unlocked`) | Affordable, or free in test mode | Open: the shackle has popped, the body hangs askew off its long leg | Down, with a hazard-yellow "flip to open" hint in the strip above it | In, upright | Sweeping, swaying | Up | Hazard yellow: `8` (or `free`) and "flip to open" |
| Open (`unlocked open`) | After the first tap, for about 4 s | Open, still hanging on the staple | Flipped up: a lid standing above the button | Turned | Sweeping, swaying | Up, uncovered | Launch red: `LAUNCH` and "press the button", with a 4 s fuse bar |
| Launched (`unlocked open on`, then `locked on`) | The second tap | Open for 0.75 s, then shut | Up for 0.75 s over the pressed button, then it swings shut | Turned | Sweeping, needles in the red | Pressed in | Mint: `LAUNCHED` until the next snapshot |
| Running (`locked on`) | While `rm -rf /` is active | Shut | Down | Turned | Sweeping, needles in the red | Pressed in, seen through the cap (a shadow across the top of the red rim) | Mint: `ON` and "28 s left" or "until stopped" |

The four classes are independent (`locked` or `unlocked`, `open`, `on`) and can sit on any ancestor of the console SVG, so the phone and the board combine them differently. The board's doomsday console is `unlocked open on`: the cap flipped open and the button pressed in.

**The open cap is its own drawing, not a squashed copy of the closed one.** `consoleSvg` draws the closed cap (`con-cap`) and an open lid (`con-lid`): a trapezoid 40 units tall, as wide as the cap at the hinge and narrower at its free edge, with a rim, an inner face, edge highlights, two reflection streaks, more tint than the closed cap (34%) and the hasp tab now pointing up. It stands in the strip above the well, which is kept clear for it (only engraved chevrons there; the ПУСК plate sits to the left over the key column), and its tab pokes just above the panel. Flipping folds the closed cap into the hinge (0.13 s) and stands the lid up from the same hinge (0.26 s, a small overshoot); closing is the reverse. Both end states are plain class styles, so a still, a frozen fixture and reduced motion show exactly the same lid without the swing.

**Taps** (always `click`, on the console art or on the plate):

- Locked: nothing is sent. The padlock rattles on its staple (0.5 s, a shake of at most 11 degrees, no flash), the toast gives the reason, and the Bread meter wobbles when the reason is bread.
- Unlocked, first tap: the cap flips open and the key turns. Nothing is sent.
- Open, second tap: the exposed button goes in under the finger and `{"t":"buy"}` is sent at once. On `ok` the cap stays up for 0.75 s so the pressed button is seen, then swings shut and the padlock locks while the effect runs. On a refusal the button comes back up and the toast explains.
- Open, no second tap for about 4 s: the cap swings shut. The padlock stays open if it can still be bought and shuts if it no longer can.

For stills, `&nuke=view` scrolls the console into view and `&nuke=open` also holds the cap open (only when it can be bought, and without the fuse).

On the board, a running `rm -rf /` is not a row. It becomes the **doomsday panel** at the top of the main column: the same console with the cap flipped open, the button pressed in and the open padlock hanging off the staple, the ОПАСНО and ПЕРИМЕТР plates, the name in stencil monospace, who did it (in stencil cream), a hazard thread, a black "T MINUS" countdown display, and a slow mushroom cloud made of rubber ducks that rises from behind the display into the empty middle of the header. The ground colour never changes and nothing flashes. Elsewhere `rm -rf /` is marked by the small trefoil button (`nukeIcon`): the announcement, the penalty chip, the operator rows. On the operator panel it is an ordinary row.

### Operator controls

- **STOP ALL:** full width, 88 px tall, pinned to the top, red, no confirmation, plain HTTP. The only red thing on the panel.
- **Health pills,** then the **state bar**: "Live", butter "HELD: everything is stopped", sky "Audience paused", coral "Waiting for the desktop". The button beside the state is always the one that undoes it. Held: a large dark Resume (`op.resume`). Audience paused and nothing held: a mint "Open audience" (`op.pause {on:false}`), because Resume would not reopen the audience. Live and offline: a quiet dashed Resume that says "nothing is held", so `op.resume` is still one tap away.
- **Running now:** a small static duck, the name, who, the time left at 16.5 px bold, a thread, and Stop.
- **Show controls:** Start round (mint) or End round; the round step as five segments; Resync challenge with its state beside it; Pause audience or Open audience (the only way to pause; while paused the state bar offers Open audience too); Max at once as five segments; Test mode (dashed, butter when on, "Turn off before the show"); and, set apart at the end with a solid ink outline, New round ("resets every wallet and every cooldown"). Start round and Resync challenge stay clickable but turn quiet and give the reason when they cannot do anything: "held: resume first", "desktop offline", "one is running", "ready in 19 s".
- **Fire an effect:** every effect with pips, tier, category, duration and any cooldown, and a bread-gold Fire. When it cannot fire the button is replaced by the word why: "running", "held", "offline".
- **Log:** the feed, newest first, through `feedText()`.
- **Login:** the duck general, one field, one button, and "Wrong token. Try again."

## Layout

### Phone (320 to 430 px portrait first)

Pinned header, a scrolling middle, pinned dock. The middle holds, in order: the rehearsal banner, the round strip, the challenge strip, the card grid, the feed ("Recent", newest first). See "The card grid and the dock". A phone on its side and tablets up to 1024 px get 3 columns and a one-row dock; 4 columns start at 1100 px.

### Board, Live (1920 x 1080 stage, scaled to fit)

- Header (100 px): the wordmark on the left with the REHEARSAL chip directly beside it in test mode, pills on the right (room note, phones, desktop). The rest of the middle is kept empty for the doomsday cloud.
- Main column (1236 px wide), top to bottom: doomsday panel (only while `rm -rf /` runs), the held or offline card, the challenge panel, the announcement, "Running now 2 of 3", then one row per running effect.
- A row is a linen patch: the duck paddling in a tinted square with water, the name, "by" and who, the thread and needle, and very large seconds on the right. Rows share the height (96 to 236 px each) and their type scales with it, so three rows are huge and five rows plus a challenge still fit with names at 38 px and by-lines at 30 px.
- When a slot is free and there is room, a dashed line invites: "1 free slot: scan the code and pick a duck". With nothing running, the empty state fills the box: a headline up to 104 px, one line under it and four ducks up to 280 px, all sized from the height of the box. The headline is "Everything is in sync" ("Buying is paused." under it when the audience is paused) and "Waiting for the desktop" when the desktop is offline: an offline board never claims to be in sync.
- Right rail (552 px): the round card when a round is on, the QR card, then the feed, cut to the lines that fit.
- Density: with five or more "units" (the console and a challenge count two each) the console panel shrinks from 292 to 236 px; with the console, a challenge and three or more other effects everything drops one more step (`.xd`): the plates go, and each row's by-line moves up beside its name ("Keyboard lag  by The OS"), which keeps the name at 44 px or more. The announcement is kept in every case.

### Board, Join

Shown when nothing is running, no round is on and no challenge is up (after 20 s of that in the live page; a board that connects to a quiet room opens on Join at once). Held and offline always use Live, because their message is there.

- Left: the **pond patch**, a 1004 px rounded square sewn into the denim like a pocket. Its hem is a 20 px band of darker denim with amber topstitch and a copper jeans rivet at each corner. Inside the hem is a 58 px stream with ripple marks that the ducks swim round, and inside that plain white cloth with the QR code. The address label ("No camera? Open" and the address at 66 px monospace) is sewn over the bottom of the patch and covers the whole bottom stretch of the stream, so a swimmer there is fully behind it and slides out at the label's ends; no head pokes out over it.
- Right: the wordmark at full size, "Scan the code, spend bread, knock the desktop out of sync.", the phones count on a tilted patch ("0 phones yet: be the first"), the desktop pill, and four large ducks on a stitched line.

### Operator

One column at 430 px: STOP ALL, health and state, Running now, Show controls, Fire an effect, Log. From 900 px (laptop) two columns: Running now and Show controls on the left, Fire an effect and Log on the right, with the health pills and the state bar on one line.

## Every fixture

| Fixture | Phone | Board | Operator |
|---|---|---|---|
| `idle` | 50 credits, five slices. Chip "0 of 3 on". 2 and 4 bread cards gold, 8 bread cards "8 ready in 30 s". Console locked: padlock shut, cap down, key out, beacon still, trefoil at full contrast, plate "8 ready in 30 s". Re-sync off: "nothing is running" | Join. With `layout=live`: "Everything is in sync" and the duck parade, no stale announcement | "Live", quiet Resume, "Nothing running." |
| `empty` | As idle, feed "Nothing yet. Be the first." | Join: "0 phones yet: be the first" | Log "Nothing yet." |
| `busy` | Chip "3 of 3: full" in lilac. Three cards ON with ring and thread, the rest "full 3 of 3". Re-sync mint | Live: announcement, three rows with seconds | Three rows with Stop, Fire shows "running" on those |
| `cooldown` | Sky buttons "12 s cooling", one card ON | Live: one row and free slots | "cooling 12 s" in the Fire list |
| `broke` | 12 credits: one slice and a bit. Every card "2 ready in 8 s" and so on. Console locked: padlock shut, plate "8 ready in 68 s"; a tap rattles the padlock and wobbles the meter. Toast "Not enough bread yet" over the header. Re-sync "ready in 18 s" | As its room state | As its room state |
| `rich` | 100 credits, ten full slices, everything gold. Console unlocked: padlock hanging open, "flip to open" over the cap and on the plate ("8 flip to open"), key in, beacon sweeping. With `&nuke=open`: the cap standing open, key turned, plate "LAUNCH press the button" | Join | "Live" |
| `held` | Chip "Stopped", lilac line, every button "held hold on", console padlocked, Re-sync "held, hold on" | Live: lilac "PAUSED FOR A MOMENT" with three sleeping ducks (it fades in over 0.6 s when STOP ALL lands), lilac pill "Paused for a moment" | Butter "HELD" bar with big Resume. Fire shows "held". Start round and Resync challenge quiet: "held: resume first" |
| `paused` | Chip "Paused", sky line, buttons "paused hold on" | Lilac pill "Buying is paused"; the empty Live state says "Everything is in sync / Buying is paused." | Sky "Audience paused" bar with a mint "Open audience" beside it; the pause control in Show controls is mint "Open audience" too |
| `offline` | Chip "Offline", coral line, buttons "offline hold on" | Live: coral "DESKTOP OFFLINE" card with the unplugged duck, coral pill, and under it "Waiting for the desktop / The ducks are ready when it is." | Coral "Waiting for the desktop" bar with the quiet Resume, capital coral pill, Fire shows "offline" |
| `test_mode` | Butter REHEARSAL banner, group headers "Mild", "Tricky", "Chaos", buttons "free", console unlocked ("free flip to open"), running cards "ON until stopped", Re-sync "free" | The big REHEARSAL chip beside the wordmark ("free, stays on until stopped") and a dashed butter frame round the whole stage; rows "until stopped" with the loop | TEST MODE pill; "Test mode: ON ... Turn off before the show." in butter |
| `round` | Round strip with the next troll, three cards "ON until stopped", the rest full | Round card with a 112 px countdown and thread; three rows "until stopped" | "Round on" pill, End round, "Next troll in 12 s" |
| `challenge_running` | Strip: "The volunteer is fighting back against Drifting window." Recent: "Resync attempt on Drifting window" | Challenge panel: the target duck, "8 beats at 100 bpm, needs 6, starts in 2 s", the caption "8 beats to come" over eight eggs on a baguette. The feed says "Resync attempt on Drifting window"; nothing says "tap Space" | "Running on Drifting window"; Resync challenge quiet: "one is running"; the log line is cut the same way |
| `challenge_mid` | The same strip | The caption "beat 5 of 8": four dull empty shells, one duckling hopping on the current beat, three eggs. It is a metronome. Nothing on it can be counted as a score | The same |
| `challenge_passed` | Mint strip: RESYNCED, "score 7, needed 6" | Mint panel: happy duckling, RESYNCED at 112 px, "Off by only 48 ms on average", score box "7, needed 6, next try in 18 s" | Mint info "Passed 7/8, needed 6"; Resync challenge "ready in 18 s" |
| `challenge_failed` | Coral strip: OUT OF SYNC, the score, "Penalty: rm -rf /"; console running: cap shut and padlocked over the pressed button, key turned, plate "ON 29 s left" | Doomsday panel (cap flipped open, button pressed in, open padlock hanging, both plates, by Penalty), coral OUT OF SYNC panel with the dizzy target duck, "Off by 183 ms", the penalty chip and score box (the only place a score is shown), the announcement, two rows "until stopped", the round card | Coral info "Failed 3/8, needed 6, penalty: rm -rf /"; the console is an ordinary running row |
| `challenge_lost` | Strip: "The resync challenge got lost. The volunteer can try again." | Shaded panel "Result lost" with the question-mark duck and when F9 works again | Info "Lost" |
| `crowded` | 320 px check: longest names on one line, chip "3 of 3 full" (no dots at this width), nickname not cut, mixed full, cooling and ON buttons | Doomsday panel, the announcement, two rows with long names fitted, feed cut to what fits, "287 phones" | Two columns at 1280 px; cooldowns and "running" in the Fire list |

## Interaction and motion

Rules for all of it: movement is slow and small; nothing flashes; no large area changes between dark and light; the fastest repeating motion is under 3 Hz. Only transforms and opacity are animated. A tap sends its message first; the animation plays afterwards and never delays it.

### Phone

| What | Trigger | Motion | Duration | Reduced motion |
|---|---|---|---|---|
| Idle bob | Always | Each duck rises 2.2 px and tips 1.6 degrees, head nods 3 degrees. Period and phase are set per duck, so no two are in step | 2.7 to 3.9 s per duck | Still |
| Blink | Always | Eyes close for about 0.2 s | Every 3.4 to 6.0 s, own rhythm per duck | Eyes stay open |
| Prop loops | Always | Zs, tiles, mirror, cane, stars and so on (see the cast table) | 1.8 to 4.3 s | Still |
| Eyes follow | Pointer move, touch, touch move | Pupils turn toward the finger, at most 2.2 units; back to their own gaze after 2.5 s | 0.16 s ease | Off |
| Press | `pointerdown` on a card | The card squashes to 103% wide, 94% tall, then springs back. Visual only, never buys | 0.07 s down, 0.3 s back | No squash (the transform is switched off) |
| Quack | Click on a duck's art or on any card button | Wings flap four times, the bill opens, a "Quack!" bubble pops and fades | 0.9 s (bubble 0.75 s) | The bill opens for 0.9 s and closes: no flapping, no bubble |
| Buy | Click on a gold button | `{"t":"buy"}` is sent at once. On `ok`: the duck takes off up and to the right, the art says "On its way!", then the duck waddles back in from the left | 0.85 s out, 1.5 s away, 0.8 s back | No flight; the toast and the button state carry it |
| Refused tap | Click on a blocked button | Nothing is sent. The toast gives the reason | Toast 0.3 s in, 2.4 s hold | Toast appears at once |
| Cannot afford | Click on a "too expensive" button, or `insufficient_credits` | The loaf wobbles twice and the slices still needed get a dashed coral outline | Wobble 0.7 s, outline 1.5 s | No wobble; the outline still shows |
| Meter fill | Credits rise | The current slice fills from the left | 1 s linear per credit | Jumps |
| Crumbs | The credits number rises | One crumb falls into the slice being earned. A frozen fixture earns nothing, so it shows none; `&run=1` shows them | 0.8 s | None |
| Console, locked tap | Click on the console art or its plate when it cannot be bought | Nothing is sent. The padlock rattles on its staple; the toast gives the reason; the loaf wobbles if the reason is bread | Rattle 0.5 s (four swings, at most 11 degrees) | Toast only (and the coral outline on the slices still needed) |
| Console, unlocking | It becomes affordable (or test mode comes on) | The shackle pops: the padlock swings 9 degrees on the staple and the body drops off the free leg and hangs askew. The "flip to open" hint appears and bobs 2.5 px | Pop 0.28 s with an overshoot; hint bob 1.8 s | The open padlock and the hint appear at once, still |
| Console, first tap | Click on the console art or its plate when the padlock is open | The cap folds into its hinge and the open lid stands up above the button; the key turns a quarter; the plate turns red with a fuse bar. Nothing is sent | Fold 0.13 s, stand 0.26 s, key 0.3 s, fuse 4 s | The open lid is shown at once, no fuse movement |
| Console, hesitation | 4 s without a second tap | The lid folds down, the cap closes, the key turns back. The padlock stays open if it can still be bought, shuts if not | 0.13 s and 0.2 s | At once |
| Console, second tap | Click while the cap is open | `{"t":"buy"}` is sent at once; the exposed button goes in. On `ok` the cap stays up 0.75 s, then swings shut and the padlock shuts | Button 0.12 s; shut as above | At once |
| Beacon and gauges | The padlock is open, the cap is open, or `rm -rf /` is running | A bright reflector crosses the beacon dome from outside one edge to outside the other, so it never jumps back and never blinks; the two needles sway out of step | 3.2 s per sweep (0.3 Hz), needles 3.1 and 2.3 s | Still |
| Re-sync | Click | `{"t":"fix"}` is sent at once; on `ok` the mint toast | Toast timing | Toast at once |
| Jump chip | Click on the trefoil chip | Smooth scroll to the console | Browser default | Jumps |

Buying is on `click`, never on `pointerdown`, so a scroll that starts on a button buys nothing.

### Board (no input from the room)

| What | Trigger | Motion | Duration | Reduced motion |
|---|---|---|---|---|
| Row duck at work | While its effect runs | Larger bob (6 px, 5.5 degrees), feet paddle, water runs, the species' prop loop | Bob 2.7 to 3.9 s, feet 0.8 s, water 2.6 s | Still |
| New purchase | An activation id not seen before | The row settles in; its duck leaps in from the upper left with a squash on landing | Row 0.5 s, duck 1 s | Appears |
| Announcement | A feed line newer than any seen | The aviator duck tows the banner in from the left, hovers with slow wing strokes, then flies off to the right | 1 s in, about 3 s hold, 0.7 s out; wings 1 stroke a second | Appears, then disappears |
| Thread | Every snapshot tick | The thread is unpicked, the needle follows | 0.25 s per step | Jumps |
| Challenge beats | Each beat of a running challenge (decorative, late by the network delay) | A metronome. The egg for the current beat is a duckling that hops 22 px once per beat. When the beat moves on, that cell becomes a dull empty shell (45% opacity, no motion) and the next egg hatches, so there is only ever one duckling. The caption counts "beat 5 of 8". A shell looks the same whether the beat was hit or missed | One beat (600 ms at 100 bpm, 1.7 Hz; never faster than 400 ms) | Eggs, the duckling and shells change, nothing hops |
| Challenge result | `passed`, `failed`, `lost` | The panel changes colour and words; the happy duckling's sparkles twinkle | Twinkle 2.4 s | Still |
| Doomsday | `rm -rf /` becomes active | The panel settles in; the duck cloud grows from the display, then breathes; each duck in it bobs out of step; three ducks drift up and fade; beacon sweeps; the needle sits in the red | Grow 2.4 s, breathe 7 s, bob 3.2 s, drift 6.5 s, sweep 3.2 s | A still cloud |
| Join swimmers | Join layout | Eight ducks paddle round the middle of the pond patch's stream, turning at two corners, passing fully behind the address label, never over the cloth | 84 s a lap (about 41 px a second) | They sit at fixed places on the stream |
| Held | `held` begins (STOP ALL) | The lilac card fades in (opacity only), so more than half the screen never snaps from dark to light. Then three sleeping ducks breathe and Zs rise | Fade 0.6 s; bob, Zs 3.3 s | The card appears at once; still |

Team keys on the board window: `J` Join, `L` Live, `A` automatic, and in fixture mode `E` replays the arrivals.

### Operator

Nothing moves. Ducks are static icons. A button goes down 2 px while pressed. Every tap sends at once.

### Fixture mode and stills

`?fixture=<name>` freezes the clock. `&t=<ms>` advances it: countdowns, the beat, the 3 s announcement, and every animation loop (all loops take `--clk` as a negative delay, so a still at a given `t` is repeatable). The pages fetch `fixtures/<name>.json` and `fixtures/qr.svg` relative to themselves, as the structure spec says (in the design workspace `final/fixtures` is a link to the shared fixtures folder). A frozen fixture shows arrivals already settled (the board's row leap, banner fly-in, held fade and cloud growth are not played on load, and the fixture toast and the Bread meter appear without a transition), so a still never catches one half way. `&run=1` lets the clock tick and plays the arrivals, so the motion can be watched; on the board `E` replays them at any time. `&layout=join` or `live` forces a board layout. `&link=reconnecting` previews that phone state. `&nuke=view` scrolls the phone to the launch console and `&nuke=open` also holds its cap open (it has no effect while the padlock is shut). `&w=<px>` pins the page width in a wide window. In fixture mode a tap animates locally, shows a mock `ok`, and records what it would have sent in `window.__sent`; nothing leaves the page.

Stills that need a real narrow viewport, a scrolled page or a scripted tap are taken inside a frame by `_harness.html` (`work/frame.py` drives it and crops the frame out): a 320 or 390 px frame is a real 320 or 390 px viewport, with no width pinning. That is how `shots/phone-real-320.png`, the `phone-*-console.png` stills, `phone-console-states.png` and the `ix-*.png` stills were made. The harness also prints what the page tried to send, which is how the cap's taps were checked: a tap on a locked cap sends nothing, the first tap on an unlocked cap sends nothing, the second sends exactly one `buy`, and after 4 s of hesitation the cap is shut again with nothing sent.

## Do and don't

Do:

- Keep `render(snapshot, ageMs)` free of interaction state. Cap open, button pushed, fired, rattling, pressed and flying live in the `ui` object (`openUntil`, `pushedAt`, `firedAt`, `rattle`, `pressed`, `away`), which `render` reads. Class names are rewritten on every tick.
- Build each card, each board row and the challenge panel once and update them in place (the `cards` and `rowEls` maps, `syncChildren`, the `setHtml` keys). Rebuilding the HTML, or re-inserting a node, restarts its animations and can swallow a tap. An arrival class (`enter`, `in`) comes off again after it has played.
- Send first, animate second. Drive success motion from one `onResult(code)` hook.
- Use `aria-disabled` on blocked buttons and keep the click handler, so a tap is answered with the reason.
- Use `buyState` for every buy control, the console included.
- Draw every duck with `duckSvg`, and give each a different seed so the cast stays out of step.
- Keep all text on a solid plate (linen, a tint, denim-deep, olive, soot). Ducks sit beside the words, never behind them.
- Keep Cyrillic as SVG text with `textLength`. Test on the Linux stage browser, where it renders in DejaVu Sans.
- Pass every feed line through `feedText()` before showing it, on every page.
- Keep the strip above the console's well clear. The open lid stands there.
- Keep the console's state in the four independent classes (`locked` or `unlocked`, `open`, `on`). The padlock shows whether it can be bought, the cap shows the first tap, the button shows the launch.
- Draw the open cap as the separate lid (`con-lid`): a trapezoid with a rim and highlights. A scaled or skewed copy of the closed cap collapses into a sliver.
- Put the control that undoes a state right beside that state (Resume beside HELD, Open audience beside Audience paused).
- Check the board at 30% (576 x 324): names, seconds and the announcement must still read.
- Clamp anything driven by the beat to 400 ms or slower.

Don't:

- Don't tint, clip, rotate, animate or overlap the QR code or its quiet zone.
- Don't use red for anything but STOP ALL (and the launch button itself, which is not on the operator panel as a control).
- Don't add an emoji, a second font, a font file to fetch, a CDN or a remote image. The one font is the Fredoka subset embedded in the page. In fixture mode the only requests are the fixture JSON and `qr.svg`.
- Don't use the radiation symbol as a character. It is the `trefoilD` path.
- Don't add state emblems to the console or the general: no star, no hammer and sickle, no flag.
- Don't grey out a blocked control. Shade the fill, keep the ink, say why.
- Don't show a countdown above 300 s. Say "until stopped".
- Don't ask anyone to tap along to the board or the phone. Beats there are late and decorative, and a beat that has gone by must never look like a hit: no duckling stays behind on a passed beat, nothing on the beat row can be counted, and the score appears only on the result card.
- Don't print the server's "tap Space on the beat!" on any page. `feedText()` cuts it.
- Don't dim the trefoil: not on the launch button, not on the header chip, not when the console is locked. Locked is the shut padlock and the plate's words, nothing else.
- Don't put anything opaque on the cap. Its tint stays light and its reflection stays in the corner, off the symbol.
- Don't bring back the embroidery hoop, wood or a clasp. The Join frame is the pond patch: denim hem, amber topstitch, copper rivets.
- Don't let a tip span more than one grid cell.
- Don't buy on `pointerdown` or `touchstart`.
- Don't ship `pinPageWidth` (in the shared helpers). It exists only because headless Chrome cannot open a window narrower than 500 px, so the 390, 320 and 430 px stills pin the page width instead. It is still in the reference build because the stills depend on it. Delete the function and its two calls when wiring the live pages. The layout itself was checked in real 320 to 430 px frames (`work/measure.html`; `shots/phone-real-320.png` and `shots/phone-real-360.png` are real frames and match the pinned stills); check 320 px once more in a device emulator after wiring.
- Don't ship `_cast.html`, `_harness.html` or `_tiles.html`. They are a contact sheet and screenshot aids.

## Wiring notes

- Phone: replace the driver block with `POST /api/join`, the `/ws?role=player` socket, `setLink("ok")` on the first snapshot, `render(snapshot, performance.now() - receivedAt)` four times a second, `onResult(code)` for each `result`, and `setLink("reconnecting")` on close. Make `send` write to the socket. Set `FIXTURE_MODE` to false so the mock answer goes away.
- Board: read `/api/info` and `/qr.svg`, open `/ws?role=board`, set `state.live = true` (this turns on the real 20 s Join switch and the 3 s announcement), and call `render` four times a second. `state.lastBusy` starts at minus infinity, so a board that connects to a quiet room shows Join at once and Live only when something happens.
- Operator: make `send` write to the socket and `stopAll` post to `/api/op/stop_all`; show the panel after login. Test STOP ALL with the socket closed: it must work over plain HTTP alone.
- The pages are built from `_src/` by `build.py` (shared CSS, shared helpers, the duck library, one source per page). The live pages can be built the same way or kept as the built single files.
- **Font.** The pages carry Fredoka as a data URI, which keeps them single files (the structure spec allows data URIs) and costs about 85 KB a page. The structure spec's shared rule still says "no web fonts": the team lead has to agree to amend that line to "no fonts fetched from the network; an embedded font is allowed". If the lead says no, delete the `@font-face` rule in `shared.css`; the pages then use the system stack and nothing clips (checked with the font removed).
- **Fixtures.** `loadFixture` and the board's QR image use `FIXTURE_BASE = "fixtures/"`, relative to the page. Nothing changes when the files move to `web/`.
- **Still to check on real hardware:** the Cyrillic labels in DejaVu Sans on the Linux stage browser (open `board.html?fixture=challenge_failed` there once; `textLength` pins the widths, the letter shapes will differ from macOS), 320 px in a phone emulator after `pinPageWidth` is gone, and the 20 s Join switch and 3 s announcement against a running server. None of these could be run from the design workspace.

## Added during the build

These came in after the design was signed off; the pages implement them.

- **Colour swap duck** (`display.color_swap`): magenta head, sky body, green bill, holding up a six-slice colour wheel that turns once every 7 s (off under reduced motion). Short copy "Colours go wrong".
- **Room cap.** The snapshot's `room.cap` is the number of effects that may run at once right now (`max_concurrent`, or 8 during a round). Fullness is shown against it: "3 of 8" during a round, never a false "full 3 of 3".
- **The nuke is locked until 5 trolls have run** (server issue 59): until then the console card is not in the menu. When it appears after being absent, it slides in under a "NUKE UNLOCKED" stamp for about 2 s (a still stamp under reduced motion). Fixture still: `&nuke=unlock`.
- **The nuke has the screen** (issue 60): while `terminal.fake_rm` runs, the desktop refuses anything new, so every phone card reads "wait / after the nuke" and a tap explains instead of sending. The other running trolls carry `paused: true`: the board greys their duck and adds a "paused for the nuke" tag beside the by-line (their timers keep running), the phone card reads "ON / paused", and the operator row gets the same tag. Fixture: `nuke_paused`.
- **Link states on the phone:** "Room full" (the server refused a join with 429: retrying with backoff) and "Cookies off" (a phone that blocks cookies cannot keep a session: it stops after 3 failed joins and says so) join connecting and reconnecting.
- **STOP ALL fallback.** If `POST /api/op/stop_all` fails or returns 401 while the operator's socket is open, the same tap also sends `op.stop_all` over the socket. The operator cookie lasts a day and is renewed on every operator socket handshake.
- **The board's `?desktop=` stage view is gone**: the board is a standalone full-screen page on its own display; the desktop has its own address.
- **The nuke, redesigned** (issue 64, from the lead's eight comments): the phone card and the board's doomsday block are now one component, `web/_src/nuke-card.js` (`NukeCard.render`, `mount`, `renderBoard`, `updateBoard`). The whole card is one engraved steel launch plate: no duck general, no stencil stripes, a mushroom button in a knurled bezel under a clear 3D cap with a padlock, a bread-pressure gauge (red zone from 8 loaves) with an odometer reading 08, a status window for the state in words ("8 bread / ready in 68 s", "flip to open", "LAUNCH / press the button", "ON / 28 s left", "cooling", "full", "held"), a key switch, a fresnel beacon, jewel lamps and an ОПАСНО / DANGER placard. There is no price button under it. While it runs, the cap and padlock stay open. The board block keeps the rubber-duck mushroom cloud and a T MINUS window, readable at 30%. The older "launch console" description above is superseded.
- **Three more ducks** (issue 79): Clock swarm (`time.clock_swarm`), a goldeneye among little clocks that each tell a different time and tick at their own speed, short copy "Wrong clocks everywhere"; Audio lag (`audio.lag`), a harlequin duck in headphones with the music trailing behind it and its quack showing up late, "Sound arrives late"; Packets out of order (`network.reorder`, operator only, so it shows on the operator panel and never on phones or the board), a redhead juggling packets numbered 3, 1, 2, "Packets arrive shuffled".
