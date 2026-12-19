// Procedural sound with WebAudio: no recordings, so no licences to track.
// Every cue comes from the simulation (phase changes, footfalls, cars pulling away, extensions).

export class Sound {
  constructor() {
    this.ctx = null;
    // Volume 0..1 and mute, remembered between visits. Starts quiet.
    const saved = parseFloat(localStorage.getItem("yeoyu.volume"));
    this.volume = Number.isFinite(saved) ? Math.max(0, Math.min(1, saved)) : 0.25;
    this.enabled = localStorage.getItem("yeoyu.muted") !== "1";
    this.musicOn = localStorage.getItem("yeoyu.music") !== "0";   // soft music under the street, on by default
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
    this.master.gain.value = this._level();
    this.master.connect(comp).connect(ctx.destination);
    this.noise = this._noiseBuffer(2, false);
    this.brown = this._noiseBuffer(6, true);
    this._ambience();
    if (this.musicOn) this.music(true);
  }

  setMusic(on) {
    this.musicOn = on;
    localStorage.setItem("yeoyu.music", on ? "1" : "0");
    this.music(on);
  }

  // The street fades down behind the results screen and comes back after.
  duck(on) { this.ambBus?.gain.setTargetAtTime(on ? 0.35 : 1, this.ctx.currentTime, 1.0); }

  // Perceptual curve: the slider's middle sounds like the middle.
  _level() { return this.enabled ? 2 * Math.pow(this.volume, 1.5) : 0; }

  _apply() {
    localStorage.setItem("yeoyu.volume", String(this.volume));
    localStorage.setItem("yeoyu.muted", this.enabled ? "0" : "1");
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
    const rumble = loop(this.brown, [["lowpass", 380]], 0.15);
    const lfo = ctx.createOscillator(); lfo.frequency.value = 0.05;
    const lfoG = ctx.createGain(); lfoG.gain.value = 0.045;
    lfo.connect(lfoG).connect(rumble.gain); lfo.start();
    // Tyres on asphalt, blocks away.
    loop(this.noise, [["bandpass", 900, 0.5], ["lowpass", 2600]], 0.018);
    // City air.
    loop(this.noise, [["highpass", 4200]], 0.006);
    this.ambGain = rumble;
    const passes = () => { this._passBy(); this._passT = setTimeout(passes, 900 + Math.random() * 3600); };
    const horns = () => { this._horn(); this._hornT = setTimeout(horns, 18000 + Math.random() * 40000); };
    this._passT = setTimeout(passes, 600);
    this._hornT = setTimeout(horns, 9000 + Math.random() * 15000);
  }

  // One car going by: tyre noise and engine swell as it approaches, sweep across, then fade.
  // Lower pitch after it passes (a light Doppler), louder and longer for closer lanes.
  _passBy() {
    if (!this.ctx || this.ctx.state !== "running") return;
    const ctx = this.ctx, t = ctx.currentTime;
    const near = Math.random();                       // 0 far lane .. 1 near lane
    const dur = 3.2 + (1 - near) * 2.5 + Math.random();
    const mid = t + dur * (0.45 + Math.random() * 0.1);
    const end = t + dur;
    const dir = Math.random() < 0.5 ? -1 : 1;
    const peak = (0.05 + 0.11 * near * near) * (Math.random() < 0.12 ? 1.6 : 1);   // the odd truck or loud car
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
    const bp = ctx.createBiquadFilter(); bp.type = "bandpass"; bp.Q.value = 0.7;
    bp.frequency.setValueAtTime(500, t);
    bp.frequency.exponentialRampToValueAtTime(1300 + 700 * near, mid);
    bp.frequency.exponentialRampToValueAtTime(420, end);
    n.connect(bp).connect(out);
    n.start(t, Math.random() * 1.5); n.stop(end + 0.05);
    // Engine: a low buzz, pitch drops a little as it goes past.
    const o = ctx.createOscillator(); o.type = "sawtooth";
    const f = 55 + Math.random() * 35;
    o.frequency.setValueAtTime(f * 1.06, t);
    o.frequency.setValueAtTime(f * 1.06, mid - 0.3);
    o.frequency.linearRampToValueAtTime(f * 0.94, mid + 0.3);
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 260;
    const og = ctx.createGain(); og.gain.value = 0.18;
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
      env.gain.linearRampToValueAtTime(0.022, t + 0.02);
      env.gain.setValueAtTime(0.022, t + len);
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

  // Soft background music: slow pad chords with a few quiet bell notes on top, under the street.
  music(on) {
    if (!this.ctx) return;
    const ctx = this.ctx, now = ctx.currentTime;
    if (!on) {
      if (!this._music) return;
      clearTimeout(this._music.timer);
      this._music.bus.gain.setTargetAtTime(0, now, 0.6);
      const old = this._music.bus;
      setTimeout(() => old.disconnect(), 4000);
      this._music = null;
      return;
    }
    if (this._music) return;
    const bus = ctx.createGain(); bus.gain.value = 0;
    const lp = ctx.createBiquadFilter(); lp.type = "lowpass"; lp.frequency.value = 1800;
    bus.connect(lp).connect(this.master);
    bus.gain.setTargetAtTime(0.4, now, 2.5);
    // Fmaj7, Em7, Dm7, Cmaj7 (as MIDI notes), four seconds each.
    const CHORDS = [[53, 57, 60, 64], [52, 55, 59, 62], [50, 53, 57, 60], [48, 52, 55, 59]];
    const hz = (n) => 440 * Math.pow(2, (n - 69) / 12);
    const m = (this._music = { bus, i: 0, timer: 0 });
    const play = () => {
      if (this._music !== m) return;
      const t = ctx.currentTime + 0.05, ch = CHORDS[m.i++ % CHORDS.length], len = 4;
      for (const n of ch) for (const det of [-4, 4]) {
        const o = ctx.createOscillator(); o.type = "triangle"; o.frequency.value = hz(n); o.detune.value = det;
        const g = ctx.createGain();
        g.gain.setValueAtTime(0, t);
        g.gain.linearRampToValueAtTime(0.022, t + 1.4);
        g.gain.setValueAtTime(0.022, t + len - 0.6);
        g.gain.linearRampToValueAtTime(0, t + len + 1.2);
        o.connect(g).connect(bus); o.start(t); o.stop(t + len + 1.3);
      }
      // Bass note an octave down.
      const b = ctx.createOscillator(); b.type = "sine"; b.frequency.value = hz(ch[0] - 12);
      const bg = ctx.createGain();
      bg.gain.setValueAtTime(0, t); bg.gain.linearRampToValueAtTime(0.05, t + 0.8); bg.gain.linearRampToValueAtTime(0, t + len + 0.8);
      b.connect(bg).connect(bus); b.start(t); b.stop(t + len + 1);
      // A few soft bell notes from the chord, an octave or two up.
      for (let k = 0; k < 3; k++) {
        if (Math.random() < 0.35) continue;
        const tt = t + 0.6 + k * 1.15 + Math.random() * 0.2, n = ch[Math.floor(Math.random() * ch.length)] + 12 * (1 + (Math.random() < 0.4));
        const o = ctx.createOscillator(); o.type = "sine"; o.frequency.value = hz(n);
        const g = ctx.createGain();
        g.gain.setValueAtTime(0, tt); g.gain.linearRampToValueAtTime(0.03, tt + 0.02); g.gain.exponentialRampToValueAtTime(0.0003, tt + 2.2);
        o.connect(g).connect(bus); o.start(tt); o.stop(tt + 2.3);
      }
      m.timer = setTimeout(play, len * 1000);
    };
    play();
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
