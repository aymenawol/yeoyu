// Loading screen for the web build, shown while Python downloads and starts in the browser.
// A dusk street: the zebra crossing is the progress bar, a faceless walker crosses as it fills,
// boxed like the camera demo (its label is the download speed), and the walk signal counts
// down the seconds left. Shown only when <html> has class "web" (set by python -m crosswalk.web).

const NS = "http://www.w3.org/2000/svg";
const W = 900, H = 330, KERB_L = 150, KERB_R = 750, ROAD_Y = 236, STRIPES = 10;
const FACTS = [
  "Crosswalk lights are timed for one walking speed. People don't all walk at one speed.",
  "At 0.6 m/s, a slow walker needs 50 seconds to cross 30 metres.",
  "Our signal adds time when someone needs it, and gives it back to cars when nobody does.",
  "This is real Python running in your browser: the same simulator and controllers as our experiments.",
  "Red box: won't make it before the light changes. Teal box: the light just gave them more time.",
  "If the camera can't see well, the signal falls back to normal timing. Safe by default.",
  "Crossings where the extra time keeps running out get flagged for a physical fix, like a median island.",
];
const STAGES = { runtime: "Downloading Python", packages: "Loading numpy", code: "Loading our simulator",
                 warmup: "Starting the signal controller", ready: "Ready" };

const el = (tag, attrs = {}, parent = null) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
};
// Deterministic pseudo-random, so the skyline is the same on every load.
const rnd = (i) => { const x = Math.sin(i * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };

function scene(svg) {
  const defs = el("defs", {}, svg);
  const sky = el("linearGradient", { id: "ldSky", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
  el("stop", { offset: "0", "stop-color": "#2a2f45" }, sky);
  el("stop", { offset: "0.55", "stop-color": "#4a3f4f" }, sky);
  el("stop", { offset: "1", "stop-color": "#7a5a52" }, sky);
  const glow = el("radialGradient", { id: "ldLamp" }, defs);
  el("stop", { offset: "0", "stop-color": "#ffd9a0", "stop-opacity": "0.55" }, glow);
  el("stop", { offset: "1", "stop-color": "#ffd9a0", "stop-opacity": "0" }, glow);
  const fade = el("linearGradient", { id: "ldFade", x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
  el("stop", { offset: "0", "stop-color": "#0d0f14", "stop-opacity": "0" }, fade);
  el("stop", { offset: "1", "stop-color": "#0d0f14", "stop-opacity": "1" }, fade);

  el("rect", { x: 0, y: 0, width: W, height: ROAD_Y, fill: "url(#ldSky)", opacity: 0.55 }, svg);
  // Skyline with lit windows.
  const city = el("g", { class: "ld-city" }, svg);
  let x = -10, i = 0;
  while (x < W) {
    const bw = 46 + rnd(i) * 70, bh = 60 + rnd(i + 50) * 120;
    el("rect", { x, y: ROAD_Y - 18 - bh, width: bw, height: bh + 18, fill: i % 2 ? "#14171f" : "#181b24" }, city);
    for (let wy = ROAD_Y - bh - 6; wy < ROAD_Y - 30; wy += 14) for (let wx = x + 7; wx < x + bw - 10; wx += 12) {
      const k = i * 31 + wx * 7 + wy;
      if (rnd(k) > 0.62) el("rect", { x: wx, y: wy, width: 5, height: 7, fill: "#f2c879", opacity: (0.25 + rnd(k + 1) * 0.55).toFixed(2), class: rnd(k + 2) > 0.93 ? "ld-flick" : "" }, city);
    }
    x += bw + 4 + rnd(i + 9) * 14;
    i++;
  }
  el("rect", { x: 0, y: ROAD_Y - 70, width: W, height: 70, fill: "url(#ldFade)", opacity: 0.5 }, svg);

  // Kerbs and road.
  el("rect", { x: 0, y: ROAD_Y - 4, width: KERB_L, height: H - ROAD_Y + 4, fill: "#2b2f38" }, svg);
  el("rect", { x: KERB_R, y: ROAD_Y - 4, width: W - KERB_R, height: H - ROAD_Y + 4, fill: "#2b2f38" }, svg);
  el("rect", { x: 0, y: ROAD_Y - 4, width: KERB_L, height: 3, fill: "#3b404b" }, svg);
  el("rect", { x: KERB_R, y: ROAD_Y - 4, width: W - KERB_R, height: 3, fill: "#3b404b" }, svg);
  el("rect", { x: KERB_L, y: ROAD_Y, width: KERB_R - KERB_L, height: H - ROAD_Y, fill: "#16191f" }, svg);

  // Zebra stripes: the progress bar.
  const stripes = [];
  const gap = (KERB_R - KERB_L) / STRIPES;
  for (let s = 0; s < STRIPES; s++) {
    const sx = KERB_L + s * gap + gap * 0.22, sw = gap * 0.56;
    el("rect", { x: sx, y: ROAD_Y + 10, width: sw, height: 70, rx: 2, fill: "#232731" }, svg);
    stripes.push(el("rect", { x: sx, y: ROAD_Y + 10, width: 0, height: 70, rx: 2, fill: "#ece8e0", class: "ld-stripe" }, svg));
  }
  // Crosswalk outline, like the cyan box in the camera demo.
  el("rect", { x: KERB_L + 4, y: ROAD_Y + 4, width: KERB_R - KERB_L - 8, height: 82, fill: "none", stroke: "#4fe3c1", "stroke-opacity": 0.55, "stroke-width": 1.5 }, svg);

  // Street lamp, left.
  el("circle", { cx: 70, cy: 92, r: 90, fill: "url(#ldLamp)" }, svg);
  el("rect", { x: 66, y: 92, width: 4, height: ROAD_Y - 92, fill: "#3a3e47" }, svg);
  el("rect", { x: 56, y: 86, width: 24, height: 7, rx: 3, fill: "#ffe2b0" }, svg);

  // Pedestrian signal, right kerb: walking figure and a countdown.
  const sig = el("g", { transform: `translate(${KERB_R + 54} 0)` }, svg);
  el("rect", { x: -2, y: 120, width: 4, height: ROAD_Y - 120, fill: "#3a3e47" }, sig);
  el("rect", { x: -24, y: 70, width: 48, height: 74, rx: 6, fill: "#0b0c10", stroke: "#2c3039" }, sig);
  const walkIcon = el("g", { class: "ld-walkicon", transform: "translate(0 92)" }, sig);
  el("circle", { cx: 1, cy: -11, r: 3.2 }, walkIcon);
  el("path", { d: "M0 -7 L-3 4 L-7 13 M-3 4 L3 7 L5 14 M-1 -5 L-7 1 M0 -5 L6 -1", fill: "none", "stroke-width": 2.6, "stroke-linecap": "round", "stroke-linejoin": "round" }, walkIcon);
  const count = el("text", { x: 0, y: 136, "text-anchor": "middle", class: "ld-count" }, sig);
  count.textContent = "--";

  // The walker: a faceless figure like the ones in the 3D view, with a tracking box.
  const walker = el("g", { class: "ld-walker" }, svg);
  const box = el("g", { class: "ld-box" }, walker);
  el("rect", { x: -22, y: -112, width: 44, height: 114, rx: 2, class: "ld-boxrect" }, box);
  const tagBg = el("rect", { x: -23, y: -131, width: 70, height: 16, rx: 2, class: "ld-tagbg" }, box);
  const tag = el("text", { x: -19, y: -119, class: "ld-tag" }, box);
  tag.textContent = "";
  el("rect", { x: -23, y: 7, width: 46, height: 4, fill: "rgba(255,255,255,0.22)" }, box);
  const bar = el("rect", { x: -23, y: 7, width: 0, height: 4, class: "ld-bar" }, box);
  el("ellipse", { cx: 0, cy: 1, rx: 17, ry: 4, fill: "rgba(0,0,0,0.45)" }, walker);
  const body = el("g", { class: "ld-body" }, walker);
  const limb = (cls, d, w) => el("path", { class: cls, d, "stroke-width": w, "stroke-linecap": "round", fill: "none" }, body);
  limb("ld-leg ld-back", "M0 -50 L0 -2", 9);
  limb("ld-arm ld-back", "M0 -86 L0 -56", 7);
  el("rect", { x: -8, y: -92, width: 16, height: 46, rx: 8, class: "ld-torso" }, body);
  el("circle", { cx: 1, cy: -101, r: 9, class: "ld-head" }, body);
  limb("ld-leg ld-front", "M0 -50 L0 -2", 9);
  limb("ld-arm ld-front", "M0 -86 L0 -56", 7);

  return { stripes, gap, walker, box, tag, tagBg, bar, count };
}

class Loader {
  constructor() {
    this.root = document.getElementById("loader");
    this.active = !!this.root && document.documentElement.classList.contains("web");
    if (!this.active) return;
    this.svg = this.root.querySelector("svg");
    this.parts = scene(this.svg);
    this.shown = 0; this.target = 0; this.rate = 0; this.stage = "runtime"; this.done = false;
    this.factI = Math.floor(Math.random() * FACTS.length);
    this._fact();
    this.factTimer = setInterval(() => this._fact(), 5200);
    this.root.classList.add("on");
    this.t0 = performance.now();
    const tick = () => { if (!this.gone) { this._draw(); requestAnimationFrame(tick); } };
    requestAnimationFrame(tick);
  }

  _fact() {
    const f = this.root.querySelector(".ld-fact");
    f.classList.add("out");
    setTimeout(() => { f.textContent = FACTS[this.factI++ % FACTS.length]; f.classList.remove("out"); }, 350);
  }

  update(m) {
    if (!this.active || this.done) return;
    if (m.type === "ready") return this.finish();
    this.stage = m.stage || this.stage;
    // Downloads are most of the time; the last steps run on this device and get a fixed share.
    const share = { runtime: [0, 0.8], packages: [0, 0.92], code: [0.92, 0.95], warmup: [0.95, 0.99] }[this.stage] || [0, 0.99];
    const byBytes = (m.frac || 0) * 0.92;
    this.target = Math.max(this.target, Math.min(share[1], Math.max(share[0], byBytes)));
    if (m.rate) this.rate = m.rate;
    this.bytes = m.bytes; this.total = m.total;
  }

  finish() {
    this.done = true;
    this.target = 1;
    this.stage = "ready";
    this.root.classList.add("ready");
    return new Promise((resolve) => setTimeout(() => {
      this.root.classList.add("out");
      setTimeout(() => { this.gone = true; clearInterval(this.factTimer); this.root.remove(); resolve(); }, 900);
    }, 1100));
  }

  hide() {
    if (!this.active || this.gone) return;
    this.done = true;
    this.root.classList.add("out");
    setTimeout(() => { this.gone = true; clearInterval(this.factTimer); this.root.remove(); }, 900);
  }

  fail(message, onFallback) {
    if (!this.active) return;
    this.done = true;
    this.root.classList.add("failed");
    this.root.querySelector(".ld-status").textContent = "Your browser couldn't start Python here.";
    this.root.querySelector(".ld-err").textContent = message || "";
    const b = this.root.querySelector(".ld-fallback");
    b.onclick = () => { this.root.classList.add("out"); setTimeout(() => { this.gone = true; this.root.remove(); }, 700); onFallback && onFallback(); };
  }

  _draw() {
    const p = this.parts, now = performance.now();
    // While waiting on this device (no bytes moving), creep forward a little so it never looks frozen.
    if (!this.done && (this.stage === "warmup" || this.stage === "code")) this.target = Math.min(0.99, this.target + 0.0006);
    this.shown += (this.target - this.shown) * (this.done ? 0.09 : 0.06);
    const prog = this.shown;
    // Stripes fill left to right.
    const filled = prog * STRIPES;
    p.stripes.forEach((s, i) => {
      const f = Math.max(0, Math.min(1, filled - i));
      s.setAttribute("width", (p.gap * 0.56 * f).toFixed(1));
    });
    // Walker position along the crossing, from the left kerb to the right one.
    const x = KERB_L - 70 + prog * (KERB_R - KERB_L + 100);
    p.walker.setAttribute("transform", `translate(${x.toFixed(1)} ${ROAD_Y + 46})`);
    const mbps = this.rate / 1e6;
    const label = this.stage === "ready" ? "ready" : this.stage === "warmup" || this.stage === "code" ? "starting" : mbps > 0.05 ? `${mbps.toFixed(1)} MB/s` : "…";
    if (p.tag.textContent !== label) {
      p.tag.textContent = label;
      p.tagBg.setAttribute("width", Math.max(44, label.length * 7 + 10));
    }
    p.bar.setAttribute("width", (46 * prog).toFixed(1));
    // Countdown: seconds left at the current rate.
    let secs = null;
    if (this.stage === "ready") secs = 0;
    else if (this.rate > 0 && this.total && this.bytes < this.total) secs = Math.ceil((this.total - this.bytes) / this.rate + 1.5);
    else if (this.stage === "warmup" || this.stage === "code") secs = 1;
    const c = secs === null ? "--" : String(Math.min(99, secs));
    if (p.count.textContent !== c) p.count.textContent = c;
    // Words.
    const st = this.root.querySelector(".ld-status");
    const mb = this.bytes ? ` · ${(this.bytes / 1e6).toFixed(1)} of ${(this.total / 1e6).toFixed(1)} MB` : "";
    const text = this.stage === "ready" ? "Ready. Crossing over…" : `${STAGES[this.stage] || "Loading"}${this.stage === "runtime" || this.stage === "packages" ? mb : ""}`;
    if (!this.root.classList.contains("failed") && st.textContent !== text) st.textContent = text;
    this.root.style.setProperty("--prog", prog.toFixed(3));
    void now;
  }
}

export const loader = new Loader();
