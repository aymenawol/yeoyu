// Procedural sound with WebAudio: no recordings, so no licences to track.
// Every cue comes from the simulation (phase changes, footfalls, cars pulling away, extensions).

export class Sound {
  constructor() {
    this.ctx = null;
    this.enabled = true;
    this.stepBudget = 0;
    this.lastLocator = 0;
  }

  // Browsers allow audio only after a user gesture.
  start() {
    if (this.ctx) { if (this.ctx.state === "suspended") this.ctx.resume(); return; }
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    const ctx = (this.ctx = new AC());
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -18; comp.ratio.value = 3;
    this.master = ctx.createGain();
    this.master.gain.value = this.enabled ? 0.9 : 0;
    this.master.connect(comp).connect(ctx.destination);
    this.noise = this._noiseBuffer(2, false);
    this.brown = this._noiseBuffer(6, true);
    this._ambience();
  }

  setEnabled(on) {
    this.enabled = on;
    if (this.master) this.master.gain.setTargetAtTime(on ? 0.9 : 0, this.ctx.currentTime, 0.15);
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

  _ambience() {
    const ctx = this.ctx;
    // Distant traffic and city: brown noise through a low filter, slowly breathing.
    const src = ctx.createBufferSource();
    src.buffer = this.brown; src.loop = true;
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 420;
    const g = ctx.createGain(); g.gain.value = 0.22;
    const lfo = ctx.createOscillator(); lfo.frequency.value = 0.07;
    const lfoG = ctx.createGain(); lfoG.gain.value = 0.07;
    lfo.connect(lfoG).connect(g.gain);
    src.connect(lp).connect(g).connect(this.master);
    src.start(); lfo.start();
    // Air: a faint high hiss.
    const air = ctx.createBufferSource();
    air.buffer = this.noise; air.loop = true;
    const hp = ctx.createBiquadFilter(); hp.type = "highpass"; hp.frequency.value = 3500;
    const ag = ctx.createGain(); ag.gain.value = 0.012;
    air.connect(hp).connect(ag).connect(this.master);
    air.start();
    this.ambGain = g;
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
