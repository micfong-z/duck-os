// oos-audio.js: the VM's sound in the desktop page (vm/docker only; no dependencies; issue #68).
// vm/docker/Dockerfile adds it to oos.html (web/desktop.html) at image build.
//
// The VM container has no sound card: oos-audio-stream sends what its "speakers" play as raw PCM,
// and websockify carries it here under the token "<page token>-audio". A Worker owns the
// WebSocket and hands the samples straight to an AudioWorklet (ScriptProcessor where there is
// none: AudioWorklet needs a secure context, so a plain http://<LAN address> page gets the
// fallback). (Firefox still delays the Worker's messages while the main thread is frozen for
// longer than the buffer; 60 ms freezes are absorbed.) The jitter buffer holds ?audio-ms=
// (default 80 ms): it drifts back to that by playing 1 % fast or slow, skips ahead if more than
// 80 ms extra piles up (a stall, a backgrounded tab), and rebuffers if it runs dry.
// Browsers start audio only after a click or key press in the page, so it resumes on the first one.
// The stream is connected only while the page plays, and only one desktop page in the browser
// plays at a time: the one last clicked into.
//
// ?audio=off  no sound        ?audio=sp  force the ScriptProcessor path
// ?audio-rate=44100  ask for that AudioContext rate (resamples)        ?audio-debug=1  log stats

const params = new URLSearchParams(location.search);
const TOKEN = params.get("token") || "";
const MODE = params.get("audio") || "";
const TARGET_MS = Number(params.get("audio-ms")) || 80;
const MAX_MS = TARGET_MS + 80;

// The jitter buffer: one ring per channel at the stream's rate, read at the context's rate with
// linear interpolation (an exact copy when the rates match). Used in the worklet (by its source,
// see PROCESSOR) and on the main thread for ScriptProcessor.
class Ring {
  constructor(channels, srcRate, outRate, targetMs, maxMs) {
    this.ch = channels;
    this.rate = srcRate;
    this.size = 1 << Math.ceil(Math.log2(srcRate * 2));
    this.mask = this.size - 1;
    this.data = Array.from({ length: channels }, () => new Float32Array(this.size));
    this.step = srcRate / outRate;
    this.target = (srcRate * targetMs) / 1000;
    this.max = (srcRate * maxMs) / 1000;
    this.slack = srcRate * 0.02;                     // 20 ms either side of the target
    this.adj = 1;                                    // 1.01: catching up, 0.99: falling back
    this.w = 0;
    this.r = 0;
    this.waiting = true;
    this.underruns = 0;
    this.skips = 0;
  }
  push(f) {
    const ch = this.ch, n = f.length / ch;
    for (let i = 0; i < n; i++) {
      const k = (this.w + i) & this.mask;
      for (let c = 0; c < ch; c++) this.data[c][k] = f[i * ch + c];
    }
    this.w += n;
    if (this.w - this.r > this.size - 4) this.r = this.w - this.target;  // overflowed (suspended)
  }
  reset() {
    this.w = this.r = 0;
    this.waiting = true;
  }
  render(out) {
    const n = out[0].length;
    if (this.w - this.r > this.max) {                // too much buffered: skip to the target
      this.r = this.w - this.target;
      this.skips++;
    }
    let i = 0;
    if (this.waiting && this.w - this.r >= this.target) this.waiting = false;
    if (!this.waiting) {
      // Drift back to the target by playing 1 % fast or slow (a jitter burst, or two clocks).
      const err = this.w - this.r - this.target;
      if (Math.abs(err) > this.slack) this.adj = err > 0 ? 1.01 : 0.99;
      else if (Math.abs(err) < this.slack / 4) this.adj = 1;
      const step = this.step * this.adj;
      for (; i < n; i++) {
        if (this.w - this.r < 2) {                    // ran dry: silence until refilled
          this.waiting = true;
          this.underruns++;
          break;
        }
        const i0 = Math.floor(this.r), f = this.r - i0;
        const a = i0 & this.mask, b = (i0 + 1) & this.mask;
        for (let o = 0; o < out.length; o++) {
          const d = this.data[Math.min(o, this.ch - 1)];
          out[o][i] = d[a] + (d[b] - d[a]) * f;
        }
        this.r += step;
      }
    }
    for (; i < n; i++) for (let o = 0; o < out.length; o++) out[o][i] = 0;
  }
  stats() {
    return { fillMs: Math.round(((this.w - this.r) * 1000) / this.rate), adj: this.adj,
      underruns: this.underruns, skips: this.skips };
  }
}

// The Worker: WebSocket, 12-byte header ("OOSA", u32 rate, u16 channels, u16 bits), then s16le
// PCM in pieces of any size. Posts {type:"format"}, {type:"pcm", data: Float32Array} and
// {type:"reset"} to its port (the worklet's) or to the main thread. Reconnects with backoff.
// It is connected only while the page tells it {on: true}, i.e. while the AudioContext runs: a
// suspended context (no click yet, or another page has the sound) plays nothing, and the samples
// would only pile up in the message queue. The stream never pauses (silence is sent too), so a
// connection that brings nothing for 2.5 s is stuck without closing: it is dropped and dialled again.
const WORKER = `
let out = self, url = "", on = false, ws = null, timer = 0, retry = 500, last = 0;
onmessage = (e) => {
  const m = e.data;
  if (m.port) out = m.port;
  if (m.url) url = m.url;
  if (m.on === true && !on) { on = true; retry = 500; connect(); }
  else if (m.on === false && on) { on = false; drop(); }
};
setInterval(() => { if (ws && Date.now() - last > 2500) { drop(); later(); } }, 500);
function drop() {                       // forget the socket: its late events must do nothing
  clearTimeout(timer);
  if (!ws) return;
  const w = ws;
  ws = null;
  w.onmessage = w.onclose = w.onerror = null;
  try { w.close(); } catch {}
  out.postMessage({ type: "reset" });
}
function later() {
  clearTimeout(timer);
  if (on) timer = setTimeout(connect, retry);
  retry = Math.min(retry * 2, 5000);
}
function connect() {
  clearTimeout(timer);
  if (!on || ws || !url) return;        // one socket at a time: two would play everything twice
  let sock;
  try { sock = new WebSocket(url, ["binary"]); } catch { later(); return; }
  ws = sock;
  last = Date.now();
  sock.binaryType = "arraybuffer";
  let fmt = null, pend = new Uint8Array(0);
  sock.onmessage = (e) => {
    last = Date.now();
    let b = new Uint8Array(e.data);
    if (pend.length) { const j = new Uint8Array(pend.length + b.length); j.set(pend); j.set(b, pend.length); b = j; }
    if (!fmt) {
      if (b.length < 12) { pend = b; return; }
      const v = new DataView(b.buffer, b.byteOffset, 12);
      if (v.getUint32(0) !== 0x4f4f5341 || v.getUint16(10, true) !== 16) { drop(); later(); return; }
      fmt = { rate: v.getUint32(4, true), channels: v.getUint16(8, true) };
      out.postMessage({ type: "format", rate: fmt.rate, channels: fmt.channels });
      retry = 500;
      b = b.subarray(12);
    }
    const n = b.length - (b.length % (2 * fmt.channels));
    pend = b.slice(n);
    if (!n) return;
    const v = new DataView(b.buffer, b.byteOffset, n), f = new Float32Array(n / 2);
    for (let i = 0; i < f.length; i++) f[i] = v.getInt16(2 * i, true) / 32768;
    out.postMessage({ type: "pcm", data: f }, [f.buffer]);
  };
  sock.onclose = () => { drop(); later(); };
}`;

const PROCESSOR = `${Ring.toString()}
registerProcessor("oos-pcm", class extends AudioWorkletProcessor {
  constructor(options) {
    super();
    this.opt = options.processorOptions;
    this.ring = null;
    this.port.onmessage = (e) => {
      if (e.data.port) e.data.port.onmessage = (m) => this.on(m.data);
      else this.on(e.data);
    };
  }
  on(m) {
    if (m.type === "format") this.ring = new Ring(m.channels, m.rate, sampleRate, this.opt.target, this.opt.max);
    else if (m.type === "pcm") { if (this.ring) this.ring.push(m.data); }
    else if (m.type === "reset") { if (this.ring) this.ring.reset(); }
    else if (m.type === "stats") this.port.postMessage(this.ring ? this.ring.stats() : {});
  }
  process(inputs, outputs) {
    if (this.ring) this.ring.render(outputs[0]);
    return true;
  }
});`;

const blobURL = (src) => URL.createObjectURL(new Blob([src], { type: "text/javascript" }));

async function start() {
  if (MODE === "off" || !TOKEN) return;
  const url = (location.protocol === "https:" ? "wss://" : "ws://") + location.host +
    "/websockify?token=" + encodeURIComponent(TOKEN + "-audio");
  let ctx;
  try {
    ctx = new AudioContext({ sampleRate: Number(params.get("audio-rate")) || 48000, latencyHint: "interactive" });
  } catch {
    ctx = new AudioContext({ latencyHint: "interactive" });   // the Ring resamples
  }
  const worker = new Worker(blobURL(WORKER));
  let path = "", stats = async () => ({});

  if (MODE !== "sp" && ctx.audioWorklet) {
    try {
      await ctx.audioWorklet.addModule(blobURL(PROCESSOR));
      const node = new AudioWorkletNode(ctx, "oos-pcm", {
        numberOfInputs: 0, outputChannelCount: [2],
        processorOptions: { target: TARGET_MS, max: MAX_MS },
      });
      node.connect(ctx.destination);
      const ch = new MessageChannel();
      node.port.postMessage({ port: ch.port1 }, [ch.port1]);
      worker.postMessage({ url, port: ch.port2 }, [ch.port2]);
      // The worklet answers only while the context renders: give up after a second, so stats()
      // still says what state the context is in.
      stats = () => new Promise((resolve) => {
        const late = setTimeout(() => resolve({ worklet: "no answer" }), 1000);
        node.port.onmessage = (e) => { clearTimeout(late); resolve(e.data); };
        node.port.postMessage({ type: "stats" });
      });
      path = "worklet";
    } catch (e) {
      console.warn("oos-audio: no AudioWorklet, using ScriptProcessor:", e);
    }
  }
  if (!path) {
    let ring = null;
    worker.onmessage = (e) => {
      const m = e.data;
      if (m.type === "format") ring = new Ring(m.channels, m.rate, ctx.sampleRate, TARGET_MS, MAX_MS);
      else if (m.type === "pcm") { if (ring) ring.push(m.data); }
      else if (m.type === "reset") { if (ring) ring.reset(); }
    };
    worker.postMessage({ url });
    const sp = ctx.createScriptProcessor(1024, 0, 2);
    sp.onaudioprocess = (e) => {
      const out = [e.outputBuffer.getChannelData(0), e.outputBuffer.getChannelData(1)];
      if (ring) ring.render(out);
      else out.forEach((o) => o.fill(0));
    };
    sp.connect(ctx.destination);
    stats = async () => (ring ? ring.stats() : {});
    path = "script-processor";
  }

  // One page plays at a time: two would echo, each about 0-40 ms apart from the other. Pages in
  // the same browser at the same address talk over a BroadcastChannel:
  // - A click or key press in a page that plays claims the sound, and every other page that
  //   plays goes quiet until it gets a click or key press of its own. So the page you last
  //   clicked into has the sound.
  // - A page that starts by itself (a browser that allows sound without a click) asks first, and
  //   goes quiet if a clicked page is playing: vm/up's new tab after a restart must not silence
  //   the stage window. With no clicked page about it plays: it fails open, never silent.
  // Only clicks claim, and only the asker acts on an answer, so two pages never silence each other.
  const me = Math.random().toString(36).slice(2);
  let holder = false, quiet = false, gestureAt = -1e9, bc = null;
  const gestured = () => performance.now() - gestureAt < 1500;
  const hush = () => { holder = false; quiet = true; ctx.suspend().catch(() => {}); };
  try { bc = new BroadcastChannel("oos-audio"); } catch {}
  if (bc) {
    bc.onmessage = (e) => {
      const m = e.data || {};
      if (!m.id || m.id === me) return;
      if (m.t === "claim") {
        holder = false;
        if (ctx.state === "running") hush();
      } else if (m.t === "who") {
        if (holder && ctx.state === "running") bc.postMessage({ t: "held", id: me, to: m.id });
      } else if (m.t === "held") {
        if (m.to === me && !holder && !gestured() && ctx.state === "running") hush();
      }
    };
  }
  // The Worker connects only while the context runs (see WORKER). The poll is a backstop: a
  // missed statechange must never leave a running page silent.
  let wasRunning = false;
  const sync = () => {
    const running = ctx.state === "running";
    if (running && !wasRunning) {
      quiet = false;
      if (bc && !holder && !gestured()) bc.postMessage({ t: "who", id: me });
    }
    wasRunning = running;
    worker.postMessage({ on: running });
  };
  ctx.addEventListener("statechange", sync);
  setInterval(sync, 1000);

  // Autoplay policy: the context may start suspended until a click or key press in this page,
  // also when another page embeds it in an iframe (the click must land inside the frame).
  // Capture phase, so noVNC's own handlers can't hide them. The claim waits until the page
  // really plays: a press that does not count for autoplay must not silence the others.
  const gesture = () => {
    gestureAt = performance.now();
    ctx.resume().then(() => {
      if (ctx.state === "running" && !holder) {
        holder = true;
        quiet = false;
        if (bc) bc.postMessage({ t: "claim", id: me });
      }
      sync();
    }, () => {});
  };
  for (const t of ["pointerdown", "mousedown", "touchend", "keydown"]) {
    window.addEventListener(t, gesture, { capture: true, passive: true });
  }
  if (ctx.state !== "running") ctx.resume().then(sync, () => {});   // allowed without a click?
  sync();

  window.oosAudio = {
    ctx, path,
    stats: async () => ({
      path, state: ctx.state, quiet, holder, rate: ctx.sampleRate, secure: window.isSecureContext,
      baseMs: Math.round((ctx.baseLatency || 0) * 1000), outputMs: Math.round((ctx.outputLatency || 0) * 1000),
      ...(await stats()),
    }),
  };
  if (params.get("audio-debug")) {
    setInterval(async () => console.log("oos-audio " + JSON.stringify(await window.oosAudio.stats())), 2000);
  }
}

start().catch((e) => console.warn("oos-audio: no sound:", e));
