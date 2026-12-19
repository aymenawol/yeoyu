// Loading screen for the web build: a small walker crossing a zebra strip in the middle of the screen,
// and one status line under it. The walker's position is the real load progress, so it reaches the far
// side when the simulator is ready. Shown only when <html> has class "web" (set by python -m crosswalk.web).

const NS = "http://www.w3.org/2000/svg";
const W = 300, H = 120, GROUND = 104, STRIPES = 9, X0 = 24, X1 = W - 24;
// Body proportions (px). Leg segments are equal; the walk cycle length follows from stride.
const SEG = 15, LEG = SEG * 2, TORSO = 26, ARM1 = 12, ARM2 = 11, HEAD = 6.5;
const HIP_SWING = 0.42;   // radians either side of vertical
const CYCLE_PX = 4 * LEG * Math.sin(HIP_SWING);   // two steps
const STAGES = { runtime: "Downloading Python", packages: "Loading numpy", code: "Loading the simulator",
                 warmup: "Starting the signal controller", ready: "Ready" };

const el = (tag, attrs, parent) => {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  parent.appendChild(e);
  return e;
};

class Loader {
  constructor() {
    this.root = document.getElementById("loader");
    this.active = !!this.root && document.documentElement.classList.contains("web");
    if (!this.active) return;
    const svg = this.root.querySelector("svg");
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    const gap = (X1 - X0) / STRIPES;
    this.stripes = [];
    for (let i = 0; i < STRIPES; i++) {
      const x = X0 + i * gap + gap * 0.18, w = gap * 0.64;
      el("rect", { x, y: GROUND + 2, width: w, height: 6, fill: "#2a2d34" }, svg);
      this.stripes.push({ r: el("rect", { x, y: GROUND + 2, width: 0, height: 6, fill: "#e8e4dc" }, svg), w, x });
    }
    const g = el("g", {}, svg);
    const limb = (color, w) => el("path", { fill: "none", stroke: color, "stroke-width": w, "stroke-linecap": "round", "stroke-linejoin": "round" }, g);
    this.backArm = limb("#8f8b84", 4.2);
    this.backLeg = limb("#8f8b84", 5.4);
    this.torso = limb("#e8e4dc", 8);
    this.head = el("circle", { r: HEAD, fill: "#e8e4dc" }, g);
    this.frontLeg = limb("#e8e4dc", 5.4);
    this.frontArm = limb("#e8e4dc", 4.2);
    this.shown = 0; this.target = 0; this.phase = 0; this.stride = 0; this.stage = "runtime";
    this.root.classList.add("on");
    this._status();
    let last = performance.now();
    const tick = (now) => {
      if (this.gone) return;
      this._draw(Math.max(0, Math.min(0.05, (now - last) / 1000)));
      last = now;
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  update(m) {
    if (!this.active || this.done) return;
    if (m.type === "ready") return this.finish();
    this.stage = m.stage || this.stage;
    // Downloads are measured in bytes. The last steps run on this device, so they get the final stretch.
    const p = { runtime: (m.frac || 0) * 0.88, packages: (m.frac || 0) * 0.88, code: 0.9, warmup: 0.94 }[this.stage] ?? 0;
    this.target = Math.max(this.target, Math.min(0.97, p));
    this.bytes = m.bytes; this.total = m.total;
    this._status();
  }

  // Ready: walk the last stretch quickly, then fade as the walker reaches the far side.
  finish() {
    if (!this.active) return Promise.resolve();
    this.done = true;
    this.stage = "ready";
    this.target = 1;
    this._status();
    return new Promise((resolve) => { this._onArrive = resolve; });
  }

  hide() {
    if (!this.active || this.gone) return;
    this.done = true;
    this._fadeOut();
  }

  fail(message, onFallback) {
    if (!this.active) return;
    this.done = true;
    this.root.classList.add("failed");
    this.root.querySelector(".ld-status").textContent = "Python couldn't start in this browser.";
    this.root.querySelector(".ld-err").textContent = message || "";
    this.root.querySelector(".ld-fallback").onclick = () => { this._fadeOut(); onFallback && onFallback(); };
  }

  _fadeOut() {
    if (this._fading) return;
    this._fading = true;
    this.root.classList.add("out");
    setTimeout(() => { this.gone = true; this.root.remove(); }, 500);
  }

  _status() {
    if (this.root.classList.contains("failed")) return;
    const mb = this.bytes && (this.stage === "runtime" || this.stage === "packages")
      ? ` · ${(this.bytes / 1e6).toFixed(1)} of ${(this.total / 1e6).toFixed(1)} MB` : "";
    const text = `${STAGES[this.stage] || "Loading"}${mb}`;
    const st = this.root.querySelector(".ld-status");
    if (st.textContent !== text) st.textContent = text;
  }

  _draw(dt) {
    // Follow the real progress closely; at the end, cover the last stretch at a brisk walk.
    const prev = this.shown;
    if (this.done && this.target === 1) this.shown = Math.min(1, this.shown + Math.max(dt * 0.9, (1 - this.shown) * 0.12));
    else this.shown += (this.target - this.shown) * Math.min(1, dt * 8);
    const x = X0 + this.shown * (X1 - X0);
    const dx = (this.shown - prev) * (X1 - X0);
    // Stripes fill as the walker passes them.
    for (const s of this.stripes) s.r.setAttribute("width", (s.w * Math.max(0, Math.min(1, (x - s.x) / s.w))).toFixed(1));
    // Gait: the cycle advances with distance walked, so feet don't slide; standing still eases to neutral.
    this.phase += (dx / CYCLE_PX) * Math.PI * 2;
    const moving = dt > 0 && dx / dt > 2;
    this.stride += ((moving ? 1 : 0) - this.stride) * Math.min(1, dt * 6);
    this._pose(x, this.phase, this.stride);
    if (this.done && this.shown >= 1 && this._onArrive) { const r = this._onArrive; this._onArrive = null; this._fadeOut(); r(); }
  }

  _pose(x, ph, k) {
    const leg = (p) => {
      const hip = HIP_SWING * Math.sin(p) * k;                     // forward is +
      // Knee: nearly straight at heel strike and through stance, bends most just after toe-off
      // (thigh slightly behind vertical, swinging forward), then straightens to reach out.
      const swing = Math.cos(p + 0.55);
      const knee = (0.08 + 0.9 * Math.max(0, swing) ** 2) * k;
      return { hip, knee };
    };
    const a = leg(ph), b = leg(ph + Math.PI);
    // The stance leg is the straighter one; the hip sits on it, so it rises as the legs pass each other.
    const stance = a.knee < b.knee ? a : b;
    const hipY = GROUND - SEG * Math.cos(stance.hip) - SEG * Math.cos(stance.hip - stance.knee);
    const hip = [x, hipY];
    const path = (pts) => "M" + pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join(" L");
    const legPts = ({ hip: t, knee }) => {
      const kx = hip[0] + SEG * Math.sin(t), ky = hip[1] + SEG * Math.cos(t);
      const s = t - knee;
      const ax = kx + SEG * Math.sin(s), ay = Math.min(GROUND, ky + SEG * Math.cos(s));
      return [hip, [kx, ky], [ax, ay], [ax + 4.5, ay + 0.5]];
    };
    const lean = 0.06 * k;
    const sh = [hip[0] + TORSO * Math.sin(lean), hip[1] - TORSO * Math.cos(lean)];
    const arm = (p) => {
      const t = -0.42 * Math.sin(p) * k;                 // opposite to the leg on the same side
      const e = t + 0.15 + 0.35 * Math.max(0, -Math.sin(p)) * k;   // elbow bends as the arm comes forward
      const ex = sh[0] + ARM1 * Math.sin(t), ey = sh[1] + ARM1 * Math.cos(t);
      return [sh, [ex, ey], [ex + ARM2 * Math.sin(e), ey + ARM2 * Math.cos(e)]];
    };
    this.frontLeg.setAttribute("d", path(legPts(a)));
    this.backLeg.setAttribute("d", path(legPts(b)));
    this.frontArm.setAttribute("d", path(arm(ph)));
    this.backArm.setAttribute("d", path(arm(ph + Math.PI)));
    this.torso.setAttribute("d", path([[hip[0], hip[1] - 2], [sh[0], sh[1] + 3]]));
    this.head.setAttribute("cx", (sh[0] + 1.5).toFixed(1));
    this.head.setAttribute("cy", (sh[1] - HEAD - 3).toFixed(1));
  }
}

export const loader = new Loader();
