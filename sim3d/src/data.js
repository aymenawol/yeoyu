// Data sources. Both produce the same shape: meta per world, and frames, where
// frames[i] = [tick for world 0, tick for world 1 ...] at a fixed dt.
// A tick has t, phase, time_left_s, veh_queue, peds[], vehicles[], events[];
// peds carry side (0 near kerb, 1 far kerb) and to_kerb_m.

const PROFILES = { US: 1.07, KR: 1.0, KR_PROTECTED: 0.7 };   // design speed, m/s (config/profiles.yaml)
const WALK_MIN_S = 7;
const APPROACH_M = 8;

// The browser engine (web build): the Python simulator in a Web Worker, started once and
// shared by every LiveSource. onProgress gets download progress until it is ready.
let engine = null;
export function browserEngine(onProgress) {
  if (engine) { if (onProgress) engine.onProgress = onProgress; return engine; }
  const worker = new Worker(new URL("./pyworker.js", import.meta.url), { type: "module" });
  const listeners = new Set();
  engine = { worker, listeners, onProgress, ready: false, failed: null, send: (m) => worker.postMessage(m) };
  engine.whenReady = new Promise((resolve, reject) => {
    worker.onmessage = (e) => {
      const m = e.data;
      if (m.type === "progress") return engine.onProgress && engine.onProgress(m);
      if (m.type === "ready") { engine.ready = true; engine.onProgress && engine.onProgress(m); return resolve(m); }
      if (m.type === "fatal") { engine.failed = m.message; return reject(new Error(m.message)); }
      for (const fn of listeners) fn(m);
    };
    worker.onerror = (e) => { engine.failed = e.message || "worker error"; reject(new Error(engine.failed)); };
  });
  return engine;
}

export class LiveSource {
  constructor({ scenario, controllers, profile = "KR", seed = 1, onMeta, onError, engine: kind = "server" }) {
    this.kind = "live";
    this.frames = [];
    this.meta = null;
    this.t0 = 0;
    this.dt = 0.1;
    this.pending = false;
    this.onMeta = onMeta;
    this.onError = onError;
    this.aids = new Map();   // person id -> "wheelchair" | "cane" for drop-ins
    const start = { op: "start", scenario, controllers, profile, seed };
    if (kind === "browser") {
      const eng = browserEngine();
      this.listener = (m) => this._message(m);
      eng.listeners.add(this.listener);
      this.engine = eng;
      this.send = (m) => eng.send(m);
      this.isOpen = () => !this.closed;
      this.send(start);
    } else {
      const proto = location.protocol === "https:" ? "wss" : "ws";
      this.ws = new WebSocket(`${proto}://${location.host}/ws`);
      this.ws.onopen = () => this.ws.send(JSON.stringify(start));
      this.ws.onmessage = (e) => this._message(JSON.parse(e.data));
      this.ws.onerror = () => onError && onError("Live server not reachable. Start it with: python -m crosswalk.live");
      this.ws.onclose = () => { this.closed = true; };
      this.send = (m) => this.ws.send(JSON.stringify(m));
      this.isOpen = () => !this.closed && this.ws.readyState === 1;
    }
  }
  _message(m) {
    if (m.type !== "meta" && !this.meta) return;   // replies meant for an earlier session
    if (m.type === "meta") {
      this.meta = m.sims;
      this.dt = m.sims[0].dt;
      this.onMeta && this.onMeta(this.meta);
    } else if (m.type === "ticks") {
      for (const f of m.data) this.frames.push(f);
      this.pending = false;
    } else if (m.type === "injected") {
      // The simulator went back to the moment on screen: drop the ticks it ran past it.
      const keep = this.frames.findIndex((f) => f[0].t >= m.t - 1e-6);
      if (keep >= 0) { this.frames.length = keep; this.cut = true; }
      this.pending = false;
      this.lastInjected = m;
      const aid = { wheelchair: "wheelchair", slow_walker: "cane" }[m.kind];
      if (aid) for (const id of m.ids) this.aids.set(id, aid);
    } else if (m.type === "finished") {
      this._finished?.(m.results);
    } else if (m.type === "error") {
      this._finishFail?.(new Error(m.message));
      this.pending = false;
      this.onError && this.onError(m.message);
    }
  }
  get tEnd() { return this.frames.length ? this.frames[this.frames.length - 1][0].t : 0; }
  // Keep the simulator a little ahead of the playhead.
  feed(playhead, lookahead = 2.0) {
    if (!this.meta || this.pending || !this.isOpen()) return;
    if (this.tEnd < playhead + lookahead * 0.6 || !this.frames.length) {
      this.pending = true;
      this.send({ op: "need", until: Math.max(playhead, this.tEnd) + lookahead });
    }
  }
  // `at` is the time on screen, so the person shows up right away rather than when playback
  // catches up with the simulator.
  inject(kind, side, at) {
    if (this.isOpen()) this.send({ op: "inject", kind, side, at });
  }
  // Totals for the whole scenario, start to end, per controller.
  finish() {
    if (!this.isOpen()) return Promise.reject(new Error("The simulator isn't connected"));
    return new Promise((resolve, reject) => {
      this._finished = (r) => { this._finished = this._finishFail = null; resolve(r); };
      this._finishFail = (e) => { this._finished = this._finishFail = null; reject(e); };
      this.send({ op: "finish" });
    });
  }
  close() {
    this.closed = true;
    if (this.engine) this.engine.listeners.delete(this.listener);
    else try { this.ws.close(); } catch (_) {}
  }
}

export class ReplaySource {
  // logs: one or more parsed event logs covering the same window (same scenario and seed).
  constructor(logs) {
    this.kind = "replay";
    this.aids = new Map();
    this.dt = logs[0].meta.dt;
    this.meta = logs.map((log) => {
      const m = log.meta;
      const v = PROFILES[m.profile] || 1.0;
      return { ...m, walk_s: WALK_MIN_S, clear_s: m.crossing_length_m / v, approach_m: APPROACH_M,
               ext_max_s: 6, source: m.source };
    });
    const n = Math.min(...logs.map((l) => l.ticks.length));
    const prepared = logs.map((l) => prepare(l));
    this.frames = [];
    for (let i = 0; i < n; i++) this.frames.push(prepared.map((p) => p[i]));
    this.t0 = this.frames.length ? this.frames[0][0].t : 0;
  }
  get tEnd() { return this.frames.length ? this.frames[this.frames.length - 1][0].t : 0; }
  feed() {}
  inject() {}
  close() {}
}

// Replay logs have no kerb side, distance to the kerb or per-tick events: infer them.
function prepare(log) {
  const side = new Map(), firstSeen = new Map();
  for (const tk of log.ticks) for (const p of tk.peds) {
    if (!firstSeen.has(p.id)) firstSeen.set(p.id, tk.t);
    if (!side.has(p.id)) {
      if (p.zone === "waiting_far") side.set(p.id, 1);
      else if (p.zone === "waiting_near") side.set(p.id, 0);
    }
  }
  const evByT = new Map();
  for (const e of log.events) {
    const k = Math.round(e.t * 10);
    if (!evByT.has(k)) evByT.set(k, []);
    evByT.get(k).push(e);
  }
  return log.ticks.map((tk) => ({
    ...tk,
    ext_used_s: 0,
    events: evByT.get(Math.round(tk.t * 10)) || [],
    peds: tk.peds.map((p) => ({
      ...p,
      side: side.has(p.id) ? side.get(p.id) : 0,
      to_kerb_m: p.zone === "approach" ? Math.max(0, APPROACH_M - p.speed_mps * (tk.t - firstSeen.get(p.id))) : 0,
    })),
  }));
}

export async function fetchJSON(url) {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) throw new Error(`${url}: ${r.status}`);
  return r.json();
}

// Sample frames at time t: returns {a, b, alpha} for each world (interpolation pair).
export function sample(source, t) {
  const f = source.frames;
  if (!f.length) return null;
  const t0 = f[0][0].t, dt = source.dt;
  let x = (t - t0) / dt;
  if (x <= 0) return { i: 0, a: f[0], b: f[0], alpha: 0 };
  const last = f.length - 1;
  if (x >= last) return { i: last, a: f[last], b: f[last], alpha: 0 };
  const i = Math.floor(x);
  return { i, a: f[i], b: f[i + 1], alpha: x - i };
}
