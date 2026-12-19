// Procedural sound with WebAudio: no recordings, so no licences to track.
// Every cue comes from the simulation (phase changes, footfalls, cars pulling away, extensions).

export class Sound {
  constructor() {
    this.ctx = null;
    // Volume 0..1 and mute, remembered between visits. Starts quiet.
    const saved = parseFloat(localStorage.getItem("buldak.volume"));
    this.volume = Number.isFinite(saved) ? Math.max(0, Math.min(1, saved)) : 0.25;
    this.enabled = localStorage.getItem("buldak.muted") !== "1";
    this.stepBudget = 0;
    this.lastLocator = 0;
    this.flow = 1;            // 1 while cars have green, low while they wait
  }

  // Browsers allow audio only after a user gesture.
  start() {
    if (this.ctx) { if (this.ctx.state === "suspended") this.ctx.resume(); return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    const ctx = (this.ctx = new AC());
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -14; comp.ratio.value = 8; comp.attack.value = 0.005;
    this.master = ctx.createGain();
    this.master.gain.value = this._level();
    this.master.connect(comp).connect(ctx.destination);
    this.noise = this._noiseBuffer(2, false);
    this.brown = this._noiseBuffer(6, true);
    this._ambience();
  }

  // Linear: 25% stays quiet, 100% peaks just under clipping after the compressor.
  _level() { return this.enabled ? 1.0 * Math.pow(this.volume, 1.0) : 0; }

  _apply() {
    localStorage.setItem("buldak.volume", String(this.volume));
    localStorage.setItem("buldak.muted", this.enabled ? "0" : "1");
    if (this.master) this.master.gain.setTargetAtTime(this._level(), this.ctx.currentTime, 0.08);
  }

  setEnabled(on) { this.enabled = on; this._apply(); }

  setVolume(v) {
    this.volume = Math.max(0, Math.min(1, v));
    if (this.volume > 0 && !this.enabled) this.enabled = true;
    this._apply();
  }

  _noiseBuffer(seconds, brown) {
    const ctx = this.ctx, n = Math.floor(ctx.sampleRate * seconds);
    const b = ctx.createBuffer(1, n, ctx.sampleRate), d = b.getChannelData(0);
    let last = 0;
    for (let i = 0; i < n; i++) {
      const w = Math.random() * 2 - 1;
      if (brown) { last = (last + 0.02 * w) / 1.02; d[i] = last * 3.5; } else d[i] = w;
    }
    return b;
  }

  // A busy street, always running underneath the simulation's own cues: a low traffic bed,
  // tyre wash, cars passing at random from either side, and now and then a distant horn.
  _ambience() {
    const ctx = this.ctx;
    const bus = (this.ambBus = ctx.createGain());
    bus.gain.value = 1;
    bus.connect(this.master);
    const loop = (buf, filters, gain) => {
      const src = ctx.createBufferSource();
      src.buffer = buf; src.loop = true;
      let node = src;
      for (const [type, f, q] of filters) {
        const b = ctx.createBiquadFilter(); b.type = type; b.frequency.value = f; if (q) b.Q.value = q;
        node = node.connect(b);
      }
      const g = ctx.createGain(); g.gain.value = gain;
      node.connect(g).connect(bus);
      src.start(0, Math.random() * 2);
      return g;
    };
    // Far traffic: low rumble that slowly swells and settles.
    const rumble = loop(this.brown, [["lowpass", 380]], 0.14);
    const lfo = ctx.createOscillator(); lfo.frequency.value = 0.05;
    const lfoG = ctx.createGain(); lfoG.gain.value = 0.04;
    lfo.connect(lfoG).connect(rumble.gain); lfo.start();
    // Tyres on asphalt, blocks away.
    loop(this.noise, [["bandpass", 900, 0.5], ["lowpass", 2600]], 0.035);
    // City air.
    loop(this.noise, [["highpass", 4200]], 0.006);
    this.ambGain = rumble;
    // Cars pass often while the car light is green and much less at red (only the odd car on the far side).
    // A pass can come with a second car close behind, as traffic does.
    const passes = () => {
      this._passBy();
      if (Math.random() < 0.3 * this.flow) setTimeout(() => this._passBy(), 300 + Math.random() * 700);
      const gap = this.flow > 0.5 ? 450 + Math.random() * 1300 : 2200 + Math.random() * 3500;
      this._passT = setTimeout(passes, gap);
    };
    const horns = () => { this._horn(); this._hornT = setTimeout(horns, 30000 + Math.random() * 50000); };
    this._passT = setTimeout(passes, 600);
    this._hornT = setTimeout(horns, 9000 + Math.random() * 15000);
  }

  // One car going by: tyre noise and engine swell as it approaches, sweep across, then fade.
  // Lower pitch after it passes (a light Doppler), louder and longer for closer lanes.
  _passBy() {
    if (!this.ctx || this.ctx.state !== "running") return;
    const ctx = this.ctx, t = ctx.currentTime;
    const near = Math.random();                       // 0 far lane .. 1 near lane
    const dur = 2.4 + (1 - near) * 2 + Math.random() * 0.8;
    const mid = t + dur * (0.45 + Math.random() * 0.1);
    const end = t + dur;
    const dir = Math.random() < 0.5 ? -1 : 1;
    const peak = (0.3 + 0.5 * near * near) * (Math.random() < 0.15 ? 1.5 : 1);   // the odd truck or loud car
    const out = ctx.createGain();
    out.gain.setValueAtTime(0.0001, t);
    out.gain.exponentialRampToValueAtTime(peak, mid);
    out.gain.exponentialRampToValueAtTime(0.0001, end);
    let dest = out;
    if (ctx.createStereoPanner) {
      const p = ctx.createStereoPanner();
      p.pan.setValueAtTime(-0.9 * dir, t);
      p.pan.linearRampToValueAtTime(0.9 * dir, end);
      out.connect(p); dest = p;
    }
    dest.connect(this.ambBus);
    // Tyres: broadband noise whose brightness peaks as it passes.
    const n = ctx.createBufferSource(); n.buffer = this.noise; n.loop = true;
    const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.Q.value = 0.6;
    bp.frequency.setValueAtTime(500, t);
    bp.frequency.exponentialRampToValueAtTime(1500 + 900 * near, mid);
    bp.frequency.exponentialRampToValueAtTime(420, end);
    n.connect(bp).connect(out);
    n.start(t, Math.random() * 1.5); n.stop(end + 0.05);
    // Engine: a low buzz, pitch drops a little as it goes past.
    const o = ctx.createOscillator(); o.type = "sawtooth";
    const f = 55 + Math.random() * 35;
    o.frequency.setValueAtTime(f * 1.08, t);
    o.frequency.setValueAtTime(f * 1.08, mid - 0.35);
    o.frequency.linearRampToValueAtTime(f * 0.9, mid + 0.35);
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 340;
    const og = ctx.createGain(); og.gain.value = 0.6;
    o.connect(lp).connect(og).connect(out);
    o.start(t); o.stop(end + 0.05);
  }

  // A distant car horn: two detuned tones, short, dulled by distance.
  _horn() {
    if (!this.ctx || this.ctx.state !== "running") return;
    const ctx = this.ctx;
    const beeps = Math.random() < 0.4 ? 2 : 1;
    const pan = Math.random() * 1.6 - 0.8;
    for (let k = 0; k < beeps; k++) {
      const t = ctx.currentTime + k * 0.32, len = beeps > 1 ? 0.18 : 0.35 + Math.random() * 0.3;
      const env = ctx.createGain();
      env.gain.setValueAtTime(0, t);
      env.gain.linearRampToValueAtTime(0.014, t + 0.02);
      env.gain.setValueAtTime(0.014, t + len);
      env.gain.linearRampToValueAtTime(0, t + len + 0.05);
      const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 1100;
      for (const fr of [415, 520]) {
        const o = ctx.createOscillator(); o.type = "square"; o.frequency.value = fr;
        o.connect(lp); o.start(t); o.stop(t + len + 0.08);
      }
      let node = lp.connect(env);
      if (ctx.createStereoPanner) { const p = ctx.createStereoPanner(); p.pan.value = pan; node = node.connect(p); }
      node.connect(this.ambBus);
    }
  }

  _out(pan = 0, gain = 1) {
    const g = this.ctx.createGain();
    g.gain.value = gain;
    if (this.ctx.createStereoPanner) {
      const p = this.ctx.createStereoPanner();
      p.pan.value = Math.max(-1, Math.min(1, pan));
      g.connect(p).connect(this.master);
    } else g.connect(this.master);
    return g;
  }

  tick(dtReal) { this.stepBudget = Math.min(6, this.stepBudget + dtReal * 30); }

  // A footfall: a short filtered noise burst. pan -1..1, gain 0..1 from distance.
  step(pan, gain, kind) {
    if (!this.ctx || !this.enabled || gain < 0.02 || this.stepBudget < 1) return;
    this.stepBudget -= 1;
    const ctx = this.ctx, t = ctx.currentTime;
    const src = ctx.createBufferSource();
    src.buffer = this.noise;
    src.playbackRate.value = 0.8 + Math.random() * 0.4;
    const bp = ctx.createBiquadFilter(); bp.type = "bandpass";
    bp.frequency.value = kind === "child" ? 1900 : 1100 + Math.random() * 400; bp.Q.value = 1.2;
    const env = ctx.createGain();
    const peak = 0.16 * gain * (kind === "child" ? 0.6 : 1);
    env.gain.setValueAtTime(0, t);
    env.gain.linearRampToValueAtTime(peak, t + 0.004);
    env.gain.exponentialRampToValueAtTime(0.0005, t + 0.09);
    src.connect(bp).connect(env).connect(this._out(pan));
    src.start(t, Math.random() * 1.5, 0.12);
  }

  // Accessible signal: a bright chirp when WALK starts.
  walkChirp() {
    if (!this.ctx || !this.enabled) return;
    const ctx = this.ctx;
    for (let k = 0; k < 3; k++) {
      const t = ctx.currentTime + k * 0.17;
      const o = ctx.createOscillator(); o.type = "sine";
      o.frequency.setValueAtTime(2900, t);
      o.frequency.exponentialRampToValueAtTime(1300, t + 0.12);
      const g = ctx.createGain();
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(0.07, t + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0005, t + 0.14);
      o.connect(g).connect(this.master);
      o.start(t); o.stop(t + 0.16);
    }
  }

  // Car light turns green: two bright rising notes.
  carGreen() { this._notes([[659, 0], [988, 0.14]], "sine", 0.075, 0.5); }

  // Car light turns red: two lower falling notes, a little rounder and longer.
  carRed() { this._notes([[494, 0], [330, 0.2]], "triangle", 0.09, 0.7); }

  _notes(notes, type, level, len) {
    if (!this.ctx || !this.enabled) return;
    const ctx = this.ctx;
    for (const [f, dt] of notes) {
      const t = ctx.currentTime + dt;
      const o = ctx.createOscillator(); o.type = type; o.frequency.value = f;
      const g = ctx.createGain();
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(level, t + 0.012);
      g.gain.exponentialRampToValueAtTime(0.0005, t + len);
      o.connect(g).connect(this.master);
      o.start(t); o.stop(t + len + 0.05);
    }
  }

  // One soft click: the countdown during clearance, or the locator tone while waiting.
  click(level = 1, freq = 1150) {
    if (!this.ctx || !this.enabled) return;
    const ctx = this.ctx, t = ctx.currentTime;
    const o = ctx.createOscillator(); o.type = "triangle"; o.frequency.value = freq;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(0.05 * level, t + 0.003);
    g.gain.exponentialRampToValueAtTime(0.0003, t + 0.05);
    o.connect(g).connect(this.master);
    o.start(t); o.stop(t + 0.06);
  }

  // A car pulling away: a low sawtooth rising in pitch through a low-pass filter.
  engine(pan, gain) {
    if (!this.ctx || !this.enabled || gain < 0.03) return;
    const ctx = this.ctx, t = ctx.currentTime;
    const o = ctx.createOscillator(); o.type = "sawtooth";
    const base = 38 + Math.random() * 10;
    o.frequency.setValueAtTime(base, t);
    o.frequency.linearRampToValueAtTime(base * 2.3, t + 1.6);
    o.frequency.linearRampToValueAtTime(base * 1.7, t + 2.2);
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass";
    lp.frequency.setValueAtTime(220, t); lp.frequency.linearRampToValueAtTime(520, t + 1.4);
    const g = ctx.createGain();
    g.gain.setValueAtTime(0, t);
    g.gain.linearRampToValueAtTime(0.09 * gain, t + 0.25);
    g.gain.linearRampToValueAtTime(0.06 * gain, t + 1.6);
    g.gain.exponentialRampToValueAtTime(0.0005, t + 2.6);
    o.connect(lp).connect(g).connect(this._out(pan));
    o.start(t); o.stop(t + 2.7);
  }

  // The system gave someone more time: a soft two-partial bell.
  bell() {
    if (!this.ctx || !this.enabled) return;
    const ctx = this.ctx, t = ctx.currentTime;
    for (const [f, a] of [[784, 0.07], [1176, 0.035], [1568, 0.015]]) {
      const o = ctx.createOscillator(); o.type = "sine"; o.frequency.value = f;
      const g = ctx.createGain();
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(a, t + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0002, t + 2.2);
      o.connect(g).connect(this.master);
      o.start(t); o.stop(t + 2.3);
    }
  }
}
