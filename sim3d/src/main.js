// Yeoyu 3D: the app shell. Rendering, post effects, cameras, playback and controls.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { Pass } from "three/addons/postprocessing/Pass.js";
import { BokehPass } from "three/addons/postprocessing/BokehPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { LiveSource, ReplaySource, fetchJSON, sample, browserEngine } from "./data.js";
import { loader } from "./loader.js";
import { CrossingWorld } from "./world.js";
import { Sound } from "./audio.js";
import { Overlay } from "./overlay.js";
import { StoryPanel, scenarioText, NAMES, ABOUT } from "./story.js";

const $ = (s) => document.querySelector(s);
const LABEL = { fixed: "Today's signal", actuated: "Push button", extend_only: "Extra time only",
                adaptive_A: "AI signal A · works today", adaptive_B: "AI signal B · needs a rule change" };
const CAMS = ["street", "cars", "signal", "overhead", "orbit", "free"];
const CAM_NAME = { street: "Street", cars: "Cars", signal: "Signal", overhead: "Overhead", orbit: "Orbit", free: "Free" };
const CONTROLLER_RE = /(stub_fixed|fixed|actuated|extend_only|adaptive_A|adaptive_B)/;

// ------------------------------------------------------------------ renderer and post
const canvas = $("#view");
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
let pixelRatio = Math.min(window.devicePixelRatio || 1, 1.5);
renderer.setPixelRatio(pixelRatio);
renderer.setSize(innerWidth, innerHeight, false);
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const pmrem = new THREE.PMREMGenerator(renderer);
const envMap = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;

const camera = new THREE.PerspectiveCamera(38, innerWidth / innerHeight, 0.1, 1500);
camera.position.set(-30, 12, -30);

// Renders one scene, or two side by side, into the composer's buffer.
class ViewsPass extends Pass {
  constructor() { super(); this.needsSwap = false; this.views = []; }
  render(r, writeBuffer, readBuffer) {
    const target = this.renderToScreen ? null : readBuffer;
    const auto = r.autoClear;
    r.autoClear = false;
    r.setRenderTarget(target);
    r.setClearColor(0x0d0f14, 1);
    r.clear();
    if (this.views.length === 1) r.render(this.views[0].scene, this.views[0].camera);
    else if (target) {
      const W = target.width, H = target.height, half = Math.floor(W / 2), gap = Math.max(1, Math.round(W / 900));
      this.views.forEach((v, i) => {
        const x = i === 0 ? 0 : half + gap, w = i === 0 ? half - gap : W - half - gap;
        target.viewport.set(x, 0, w, H);
        target.scissor.set(x, 0, w, H);
        target.scissorTest = true;
        r.setRenderTarget(target);
        r.render(v.scene, v.camera);
      });
      target.viewport.set(0, 0, W, H);
      target.scissor.set(0, 0, W, H);
      target.scissorTest = false;
      r.setRenderTarget(target);
    }
    r.autoClear = auto;
  }
}

const GradeShader = {
  uniforms: { tDiffuse: { value: null }, time: { value: 0 }, grain: { value: 0.045 }, vignette: { value: 0.32 },
              res: { value: new THREE.Vector2(1, 1) } },
  vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
  fragmentShader: `uniform sampler2D tDiffuse; uniform float time, grain, vignette; uniform vec2 res; varying vec2 vUv;
    float h(vec2 p){ p = fract(p*vec2(443.897, 441.423)); p += dot(p, p.yx+19.19); return fract((p.x+p.y)*p.x); }
    void main(){
      vec3 c = texture2D(tDiffuse, vUv).rgb;
      float l = dot(c, vec3(0.299,0.587,0.114));
      c = mix(vec3(l), c, 0.88);                                // a touch desaturated
      c += vec3(-0.012, 0.0, 0.022) * (1.0 - l) + vec3(0.02, 0.008, -0.012) * l;   // cool shadows, warm highlights
      vec2 q = vUv - 0.5; q.x *= res.x / res.y;
      c *= 1.0 - vignette * smoothstep(0.35, 1.05, length(q));
      float n = h(vUv * res + fract(time) * 917.0) - 0.5;
      c += n * grain * (0.55 + 0.45 * (1.0 - l));
      gl_FragColor = vec4(c, 1.0);
    }`,
};

const composer = new EffectComposer(renderer);
const views = new ViewsPass();
composer.addPass(views);
const bokeh = new BokehPass(new THREE.Scene(), camera, { focus: 30, aperture: 0.00009, maxblur: 0.006 });
composer.addPass(bokeh);
const bloom = new UnrealBloomPass(new THREE.Vector2(innerWidth, innerHeight), 0.5, 0.55, 0.82);
composer.addPass(bloom);
composer.addPass(new OutputPass());
const grade = new ShaderPass(GradeShader);
composer.addPass(grade);

function resize() {
  const w = innerWidth, h = innerHeight;
  renderer.setPixelRatio(pixelRatio);
  renderer.setSize(w, h, false);
  composer.setPixelRatio(pixelRatio);
  composer.setSize(w, h);
  grade.uniforms.res.value.set(w * pixelRatio, h * pixelRatio);
  setAspect();
}
function setAspect() {
  camera.aspect = (state.split ? innerWidth / 2 : innerWidth) / innerHeight;
  camera.updateProjectionMatrix();
}
addEventListener("resize", resize);

// ------------------------------------------------------------------ state
const state = {
  mode: "live", scenario: "senior_zone_30m", controller: "adaptive_A", compare: false, split: false,
  t: 0, prevT: 0, playing: true, speed: 1, source: null, worlds: [], cam: "orbit", debug: false,
  seenScenarios: new Set(), mine: new Map(), placing: false, hoverKerb: null,
  logs: [], scenarios: [], serverUp: false, lastCount: null, lastLocator: 0, lastPhase: null, text: true, stories: [],
};
const sound = new Sound();
const overlay = new Overlay($("#tags"));

// ------------------------------------------------------------------ cameras
const controls = new OrbitControls(camera, canvas);
controls.enableDamping = true;
controls.dampingFactor = 0.08;
controls.enabled = false;
controls.maxPolarAngle = Math.PI * 0.495;
controls.minDistance = 2;
controls.maxDistance = 260;
const camGoal = { pos: new THREE.Vector3(), target: new THREE.Vector3(), fov: 38, aperture: 0.00009 };
const camTarget = new THREE.Vector3(0, 1, 0);
let camClock = 0;

function presetFor(name, L, time) {
  const h = L / 2;
  switch (name) {
    case "street": return { pos: [-8.5, 1.45, -h - 4.2], target: [2, 1.2, -h * 0.1], fov: 46, aperture: 0.00012 };
    case "signal": return { pos: [4.6, 2.45, -h + 2.6], target: [2.6, 2.6, -h - 0.4], fov: 32, aperture: 0.00042 };
    case "cars": {
      // A driver's eye in the middle of the road, far enough back to see the signals, the crossing and both kerbs.
      const d = 10 + L * 0.42, W = h + 3.5;
      const hfov = 2 * Math.atan(W / d);
      const fov = THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(hfov / 2) / camera.aspect)) + 4;
      return { pos: [-d, 1.3, 0], target: [4, 1.15, 0], fov: Math.min(80, Math.max(30, fov)), aperture: 0.00003 };
    }
    case "overhead": return { pos: [-4, L * 1.25 + 16, -L * 0.27 - 6], target: [0, 0, L * 0.15], fov: 38, aperture: 0.00003 };
    case "orbit": default: {
      // An ellipse that stays inside the street corridor (buildings line both sides).
      const a = -2.0 + time * 0.035;
      return { pos: [Math.cos(a) * (L + 20), 8 + L * 0.2, Math.sin(a) * (h + 3.2)], target: [0, 0.8, 0], fov: 38, aperture: 0.00007 };
    }
  }
}
function setCam(name) {
  state.cam = name;
  document.querySelectorAll("#camMenu button").forEach((b) => b.classList.toggle("on", b.dataset.cam === name));
  $("#camBtn span").textContent = CAM_NAME[name] || name;
  controls.enabled = name === "free";
  if (name === "free") controls.target.copy(camTarget);
}
function updateCamera(dtReal) {
  const L = state.worlds[0]?.L || 20;
  camClock += dtReal;
  if (state.cam === "free") {
    controls.update();
    camTarget.copy(controls.target);
  } else {
    const p = presetFor(state.cam, L, camClock);
    camGoal.pos.set(...p.pos);
    camGoal.target.set(...p.target);
    camGoal.fov = p.fov;
    camGoal.aperture = p.aperture;
    // Slow handheld drift.
    camGoal.pos.x += Math.sin(camClock * 0.21) * 0.18;
    camGoal.pos.y += Math.sin(camClock * 0.17 + 1.3) * 0.08;
    camGoal.target.x += Math.sin(camClock * 0.13 + 2.1) * 0.12;
    // Half-width views: pull back (or widen at street level, where pulling back would enter the buildings).
    if (state.split && state.cam === "overhead") camGoal.pos.sub(camGoal.target).multiplyScalar(1.4).add(camGoal.target);
    else if (state.split && state.cam === "orbit") { camGoal.pos.x *= 1.4; camGoal.pos.y *= 1.35; } else if (state.split && state.cam === "street") camGoal.fov += 16;
    const k = 1 - Math.exp(-dtReal * (state.cam === "orbit" ? 2.2 : 1.1));
    camera.position.lerp(camGoal.pos, k);
    camTarget.lerp(camGoal.target, k);
    camera.fov += (camGoal.fov - camera.fov) * k;
    camera.updateProjectionMatrix();
    camera.lookAt(camTarget);
  }
  const u = bokeh.uniforms;
  u.focus.value = camera.position.distanceTo(camTarget);
  u.aperture.value += ((state.cam === "free" ? 0.00006 : camGoal.aperture) - u.aperture.value) * 0.05;
}

// ------------------------------------------------------------------ worlds and sources
function clearWorlds() {
  for (const w of state.worlds) w.dispose();
  for (const p of state.stories) p.dispose();
  state.worlds = [];
  state.stories = [];
  views.views = [];
}
function buildWorlds(metas) {
  clearWorlds();
  state.worlds = metas.map((m) => new CrossingWorld(m, envMap));
  for (const w of state.worlds) { w.debugLabels = state.debug; w.aids = state.source?.aids; }
  views.views = state.worlds.map((w) => ({ scene: w.scene, camera }));
  state.split = state.worlds.length > 1;
  document.body.classList.toggle("split", state.split);
  bokeh.enabled = !state.split;
  if (!state.split) bokeh.scene = state.worlds[0].scene;
  state.stories = metas.map((m) => new StoryPanel($("#stories"), m));
  setAspect();
  const key = `${metas[0].scenario}|${metas.map((m) => m.controller).join(",")}`;
  // With captions off, scenario cards don't open by themselves (I still shows one).
  if (key !== state.introKey) { state.introKey = key; if (state.captions) showIntro(); }
}

async function start() {
  state.source?.close();
  state.source = null;
  state.t = state.prevT = 0;
  state.lastCount = null;
  state.lastIdx = null;
  state.mine.clear();
  const myRun = (state.run = (state.run || 0) + 1);
  if (state.mode === "live") {
    const ctrls = state.compare ? ["fixed", state.controller === "fixed" ? "adaptive_A" : state.controller] : [state.controller];
    state.source = new LiveSource({
      scenario: state.scenario, controllers: ctrls, engine: state.engine,
      onMeta: (metas) => { if (state.run === myRun) buildWorlds(metas); },
      onError: (msg) => toast(msg, 4000),
    });
  } else {
    const file = $("#logsel").value;
    if (!file) return toast("No replay logs found in results/logs");
    const files = [file];
    if (state.compare) {
      const m = CONTROLLER_RE.exec(file);
      const other = m ? file.replace(m[0], m[0] === "fixed" ? "adaptive_A" : "fixed") : null;
      if (other && state.logs.includes(other)) {
        if (m[0] === "fixed") files.push(other); else files.unshift(other);
      } else toast("No matching fixed-timing log to compare with");
    }
    try {
      const logs = await Promise.all(files.map((f) => (state.logCache?.[f]) || fetchJSON(`logs/${encodeURIComponent(f)}`)));
      if (state.run !== myRun) return;
      state.source = new ReplaySource(logs);
      state.t = state.prevT = state.source.t0;
      buildWorlds(state.source.meta);
    } catch (e) { toast(`Could not load replay: ${e.message}`, 4000); }
  }
}

function scrubTo(t) {
  if (!state.source) return;
  const f = state.source.frames;
  if (!f.length) return;
  state.t = Math.max(f[0][0].t, Math.min(state.source.tEnd, t));
  state.prevT = state.t;
  state.lastIdx = null;
  for (const w of state.worlds) w.reset();
  for (const p of state.stories) p.reset();
}

// ------------------------------------------------------------------ main loop
const timer = new THREE.Timer();
const tmp = new THREE.Vector3();
const events = [];
let fpsAvg = 60, lowFor = 0, debugClock = 0, frameN = 0;

function spatial(x, z) {
  tmp.set(x, 1, z).applyMatrix4(camera.matrixWorldInverse);
  const d = tmp.length();
  return { pan: tmp.x / Math.max(d, 3), gain: 1 / (1 + d * 0.09) };
}

function frame(ts) {
  requestAnimationFrame(frame);
  timer.update(ts);
  const dtReal = Math.min(0.1, timer.getDelta());
  const src = state.source;
  let s = null;
  if (src && src.frames.length && state.worlds.length) {
    if (state.playing) {
      let t = state.t + dtReal * state.speed;
      if (src.kind === "live") t = Math.min(t, src.tEnd);
      else if (t >= src.tEnd) { t = src.t0; for (const w of state.worlds) w.reset(); for (const p of state.stories) p.reset(); state.prevT = t; state.lastIdx = null; }
      state.t = t;
    }
    src.feed(state.t, Math.max(2, state.speed * 1.2));
    if (src.kind === "live" && src.frames.length > 7000) { src.frames.splice(0, 1000); state.lastIdx = null; }
    const dtSim = state.t - state.prevT;
    state.prevT = state.t;
    s = sample(src, state.t);
    events.length = 0;
    if (s) {
      // Ticks crossed since the last frame (events must not be lost at 8x).
      const from = state.lastIdx ?? s.i, to = s.i;
      const crossed = dtSim > 0 && to > from && to - from < 400 ? src.frames.slice(from + 1, to + 1) : [];
      state.lastIdx = s.i;
      state.worlds.forEach((w, i) => {
        const mine = crossed.map((f) => f[i]);
        const n0 = events.length;
        w.update(s.a[i], s.b[i], s.alpha, state.t, dtSim, dtReal, events, mine);
        for (let k = n0; k < events.length; k++) events[k].w = i;
        state.stories[i]?.update(w.tick, mine, dtReal);
      });
    }
    handleEvents(s, dtReal);
    syncScrub();
  } else if (src) src.feed(0);
  updateCamera(dtReal);
  grade.uniforms.time.value = ts / 1000;
  if (views.views.length) composer.render(dtReal);
  else { renderer.setRenderTarget(null); renderer.setClearColor(0x0d0f14, 1); renderer.clear(); }
  // People the viewer just added get amber marks.
  const inj = state.source?.lastInjected;
  if (inj && inj !== state.seenInjected) { state.seenInjected = inj; for (const id of inj.ids) state.mine.set(id, performance.now()); }
  overlay.draw(state.worlds, camera, state.split, state.text, state.mine);
  // Kerbs light up amber while adding someone, during the first tip, or under the mouse.
  const tip = performance.now() < (state.tipUntil || 0);
  state.worlds.forEach((w, i) => w.setKerbGlow([0, 1].map((side) =>
    state.mode !== "live" ? 0 : state.placing || tip ? 1 : state.hoverKerb && state.hoverKerb[0] === i && state.hoverKerb[1] === side ? 0.8 : 0), ts / 1000));
  if (frameN++ === 20) $("#fade").classList.add("out");
  adaptQuality(dtReal);
  debugClock += dtReal;
  if (state.debug && debugClock > 0.25) { debugClock = 0; updateDebug(s); }
}

// Sound cues come from the world shown on the right (the controller being demonstrated).
function handleEvents(s, dtReal) {
  sound.tick(dtReal);
  if (!s) return;
  const main = state.worlds.length - 1;
  const tick = s.a[main];
  const audible = state.playing && state.speed <= 2;
  let rang = false;
  for (const e of events) {
    if (e.type === "phase" && e.w === main && state.playing) {
      // The car light: a rising chime for green, a lower falling tone for red, nothing for yellow.
      if (e.phase === "VEH_GREEN" && e.prev) sound.carGreen();
      else if (e.phase === "ALL_RED" && e.prev) sound.carRed();
      else if (e.phase === "WALK") sound.walkChirp();
    }
    if (!audible) continue;
    if (e.type === "step") { const p = spatial(e.x, e.z); sound.step(p.pan, p.gain, e.kind); }
    if (e.type === "extension" && !rang) { sound.bell(); rang = true; }
  }
  // Countdown tick each second of clearance; a quiet locator tone while waiting.
  if (tick.phase === "CLEARANCE") {
    const n = Math.ceil(tick.time_left_s);
    if (n !== state.lastCount && state.lastCount !== null && audible) sound.click(1, 1150);
    state.lastCount = n;
  } else state.lastCount = null;
  if (tick.phase !== "WALK" && tick.phase !== "CLEARANCE" && audible && state.t - state.lastLocator >= 1) {
    sound.click(0.25, 880);
    state.lastLocator = state.t;
  }
  if (state.t < state.lastLocator) state.lastLocator = state.t;
}

function adaptQuality(dtReal) {
  if (dtReal <= 0) return;
  fpsAvg += (1 / dtReal - fpsAvg) * 0.05;
  if (fpsAvg < 25 && pixelRatio > 1) {   // some hosts cap at 30 fps, so only step down when really slow
    lowFor += dtReal;
    if (lowFor > 3) { pixelRatio = Math.max(1, pixelRatio - 0.25); lowFor = 0; resize(); }
  } else lowFor = 0;
}

function updateDebug(s) {
  const lines = [`t ${state.t.toFixed(1)} s   ${fpsAvg.toFixed(0)} fps   px ${pixelRatio}`];
  if (s) state.worlds.forEach((w, i) => {
    const tk = s.a[i];
    const people = tk.peds.length, onX = tk.peds.filter((p) => p.zone === "crosswalk").length;
    lines.push(`${w.meta.controller.padEnd(11)} ${tk.phase.padEnd(10)} ${tk.time_left_s.toFixed(1).padStart(5)} s  ` +
      `queue ${tk.veh_queue}  people ${people} (${onX} crossing)  ext ${(tk.ext_used_s || 0).toFixed(0)} s`);
  });
  lines.push(`${state.mode} · ${state.worlds[0]?.meta.scenario || ""} · L ${state.worlds[0]?.L ?? ""} m`);
  $("#debug").textContent = lines.join("\n");
}

// ------------------------------------------------------------------ controls
const scrub = $("#scrub");
let scrubbing = false;
function syncScrub() {
  const src = state.source;
  if (!src || scrubbing || !src.frames.length) return;
  scrub.min = src.frames[0][0].t;
  scrub.max = Math.max(src.tEnd, +scrub.min + 0.1);
  scrub.value = state.t;
}
scrub.addEventListener("input", () => { scrubbing = true; scrubTo(+scrub.value); });
scrub.addEventListener("change", () => { scrubbing = false; });

function setPlaying(p) {
  state.playing = p;
  $("#playicon").innerHTML = p ? '<path d="M7 5h3.5v14H7zM13.5 5H17v14h-3.5z"/>' : '<path d="M8 5v14l11-7z"/>';
}
$("#play").onclick = () => { sound.start(); setPlaying(!state.playing); };
$("#speed").onchange = (e) => { state.speed = +e.target.value; };
// Volume control, top right. Starts at the saved level (25% the first time).
const volEl = $("#volume");
const showVol = () => {
  volEl.value = sound.enabled ? sound.volume : 0;
  $("#vol").classList.toggle("muted", !sound.enabled || sound.volume === 0);
  $("#sound").title = sound.enabled ? "Mute (M)" : "Unmute (M)";
};
showVol();
// Bottom-left text on or off: the short captions and the scenario card. Remembered between visits.
state.captions = localStorage.getItem("yeoyu.captions") !== "0";
const showCaps = () => {
  document.body.classList.toggle("nocaptions", !state.captions);
  $("#capBtn").classList.toggle("off", !state.captions);
  $("#capBtn").title = state.captions ? "Hide captions (L)" : "Show captions (L)";
};
showCaps();
$("#capBtn").onclick = () => {
  state.captions = !state.captions;
  localStorage.setItem("yeoyu.captions", state.captions ? "1" : "0");
  if (!state.captions) hideIntro();
  showCaps();
  toast(state.captions ? "Captions on" : "Captions off. Press I for the scenario card.");
};
// Music on or off, under the volume control. Remembered between visits.
const musicEl = $("#musicVol");
const showMusic = () => {
  $("#musicBtn").classList.toggle("off", !sound.musicOn);
  $("#musicBtn").title = sound.musicOn ? "Music off (N)" : "Music on (N)";
  musicEl.value = sound.musicOn ? sound.musicVolume : 0;
};
musicEl.oninput = () => {
  sound.start();
  const v = +musicEl.value;
  sound.setMusicVolume(v);
  if (v > 0 && !sound.musicOn) sound.setMusic(true);
  if (v === 0 && sound.musicOn) sound.setMusic(false);
  showMusic();
};
showMusic();
$("#musicBtn").onclick = () => { sound.start(); if (!sound.musicOn && sound.musicVolume === 0) sound.setMusicVolume(0.6); sound.setMusic(!sound.musicOn); showMusic(); };
$("#sound").onclick = () => {
  sound.start();
  if (!sound.enabled || sound.volume === 0) { sound.setEnabled(true); if (sound.volume === 0) sound.setVolume(0.25); }
  else sound.setEnabled(false);
  showVol();
};
volEl.oninput = () => { sound.start(); sound.setVolume(+volEl.value); if (+volEl.value === 0) sound.setEnabled(false); showVol(); };
// Audio may only start after a gesture: the first click, tap or key anywhere starts the street.
addEventListener("pointerdown", () => sound.start(), { capture: true });
$("#compare").onclick = () => { state.compare = !state.compare; $("#compare").classList.toggle("on", state.compare); start(); };
// Camera drop-up: the button shows the current camera; clicking it opens the list above.
const camMenu = $("#camMenu");
$("#camBtn").onclick = (e) => { e.stopPropagation(); camMenu.classList.toggle("hidden"); };
document.querySelectorAll("#camMenu button").forEach((b) => (b.onclick = () => { setCam(b.dataset.cam); camMenu.classList.add("hidden"); }));
addEventListener("pointerdown", (e) => { if (!e.target.closest("#camwrap")) camMenu.classList.add("hidden"); });

// Help and about, under the volume control.
function toggleHelp(open = $("#help").classList.contains("hidden")) {
  $("#help").classList.toggle("hidden", !open);
  $("#hint").classList.toggle("on", open);
}
$("#hint").onclick = () => toggleHelp();
$("#help .help-x").onclick = () => toggleHelp(false);
document.querySelectorAll("#mode button").forEach((b) => (b.onclick = () => setMode(b.dataset.mode)));
$("#scenario").onchange = (e) => { state.scenario = e.target.value; start(); };
$("#controller").onchange = (e) => { state.controller = e.target.value; start(); };
$("#logsel").onchange = () => start();

function setMode(mode) {
  if (mode === "live" && !state.serverUp) return toast("Live mode needs the server: python -m crosswalk.live", 4000);
  if (mode === "live" && state.engine === "browser" && !browserEngine().ready)
    return toast(browserEngine().failed ? "Python couldn't start in this browser. Replay still works." : "Still loading Python…", 3000);
  state.mode = mode;
  document.querySelectorAll("#mode button").forEach((b) => b.classList.toggle("on", b.dataset.mode === mode));
  $("#scenario").classList.toggle("hidden", mode !== "live");
  $("#controller").classList.toggle("hidden", mode !== "live");
  $("#logsel").classList.toggle("hidden", mode !== "replay");
  $("#addBtn").classList.toggle("hidden", mode !== "live");
  $("#skipEnd").classList.toggle("hidden", mode !== "live");
  if (mode !== "live") setPlacing(false);
  start();
}

// A card that says what this scenario is and what to watch for. The simulation waits behind it.
function showIntro() {
  const metas = state.worlds.map((w) => w.meta);
  if (!metas.length) return;
  const [title, what, watch] = scenarioText(metas[0]);
  const box = $("#intro");
  box.querySelector(".kicker").textContent = metas.length > 1 ? "Side by side" : NAMES[metas[0].controller] || metas[0].controller;
  box.querySelector(".watch").dataset.label = "Watch";
  box.querySelector("h1").textContent = title;
  box.querySelector(".what").textContent = what;
  box.querySelector(".watch").textContent = watch;
  box.querySelector(".watch").classList.toggle("hidden", !watch);
  box.querySelector(".cmp").textContent = metas.length > 1
    ? `Left: ${NAMES[metas[0].controller] || metas[0].controller}. Right: ${NAMES[metas[1].controller] || metas[1].controller}. Same people, same moment.`
    : "";
  // What the signal being shown does (the right-hand one when comparing).
  const c = metas[metas.length - 1].controller, sig = box.querySelector(".sig");
  sig.innerHTML = "";
  if (ABOUT[c]) { const b = document.createElement("b"); b.textContent = `${NAMES[c] || c}: `; sig.append(b, ABOUT[c]); }
  // The first time a scenario appears it opens in the middle of the screen, then settles bottom left.
  // After that it opens straight in the bottom left.
  clearTimeout(showIntro.settle);
  const first = !state.seenScenarios.has(metas[0].scenario);
  state.seenScenarios.add(metas[0].scenario);
  box.style.transition = "none";
  box.classList.toggle("center", first);
  void box.offsetWidth;
  box.style.transition = "";
  if (first) showIntro.settle = setTimeout(() => box.classList.remove("center"), 2600);
  box.classList.remove("hidden");
  state.wasPlaying = state.playing;
  setPlaying(false);
}
function hideIntro() {
  if ($("#intro").classList.contains("hidden")) return;
  $("#intro").classList.add("hidden");
  clearTimeout(showIntro.settle);
  setPlaying(true);
  // Once per visit, show where people can be added.
  if (!state.tipShown && state.mode === "live") { state.tipShown = true; state.tipUntil = performance.now() + 4500; toast("Tip: press Add person, or click a kerb, to add someone", 4500); }
}
$("#intro").onclick = () => { sound.start(); hideIntro(); };

function toast(msg, ms = 2200) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toast.h);
  toast.h = setTimeout(() => t.classList.remove("show"), ms);
}

addEventListener("keydown", (e) => {
  if (e.target.tagName === "SELECT" || e.target.tagName === "INPUT" && e.target.type !== "range") return;
  if (e.target.id === "volume" || e.target.id === "musicVol") return;
  sound.start();
  const k = e.key.toLowerCase();
  if (!$("#results").classList.contains("hidden")) { if (k === "escape") closeResults(false); return; }
  if (!$("#intro").classList.contains("hidden") && !["i", "f", "h"].includes(k)) { e.preventDefault(); hideIntro(); wake(); return; }
  if (k === " ") { e.preventDefault(); setPlaying(!state.playing); }
  else if (k === "arrowleft") scrubTo(state.t - 5);
  else if (k === "arrowright") scrubTo(state.t + 5);
  else if ("123456".includes(k) && k) setCam(CAMS[+k - 1]);
  else if (k === "a") $("#addBtn").click();
  else if (k === "e") skipToEnd();
  else if (k === "?" || k === "/") toggleHelp();
  else if (k === "c") $("#compare").click();
  else if (k === "d") { state.debug = !state.debug; $("#debug").classList.toggle("hidden", !state.debug); for (const w of state.worlds) w.debugLabels = state.debug; }
  else if (k === "h") document.body.classList.toggle("nodock");
  else if (k === "t") { state.text = !state.text; document.body.classList.toggle("notext", !state.text); }
  else if (k === "i") { if ($("#intro").classList.contains("hidden")) showIntro(); else hideIntro(); }
  else if (k === "m") $("#sound").click();
  else if (k === "n") $("#musicBtn").click();
  else if (k === "l") $("#capBtn").click();
  else if (k === "f") { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen?.(); }
  else if (k === "escape") { hideDropin(); setPlacing(false); toggleHelp(false); camMenu.classList.add("hidden"); }
  wake();
});

// The dock hides itself while the mouse is still.
let idleTimer;
function wake() {
  document.body.classList.remove("idle");
  clearTimeout(idleTimer);
  idleTimer = setTimeout(() => { if (!$("#dock").matches(":hover") && !document.activeElement?.closest?.("#dock")) document.body.classList.add("idle"); }, 3500);
}
addEventListener("pointermove", wake);

// Adding people (live mode): press Add person (or A) and click a kerb, or click a kerb directly.
// Kerbs light up amber under the mouse and while placing; the picker opens where you clicked.
const ray = new THREE.Raycaster();
let downAt = null, dropSide = 0;
function kerbAt(x, y) {
  if (!state.worlds.length) return null;
  let ix = 0, x0 = 0, w = innerWidth;
  if (state.split) { ix = x < innerWidth / 2 ? 0 : 1; w = innerWidth / 2; x0 = ix * w; }
  ray.setFromCamera(new THREE.Vector2(((x - x0) / w) * 2 - 1, -(y / innerHeight) * 2 + 1), camera);
  const hit = ray.intersectObjects(state.worlds[ix].kerbs, false)[0];
  return hit ? [ix, hit.object.userData.side] : null;
}
function setPlacing(on) {
  state.placing = on && state.mode === "live";
  document.body.classList.toggle("placing", state.placing);
  $("#placehint").classList.toggle("hidden", !state.placing);
}
$("#addBtn").onclick = () => { hideDropin(); setPlacing(!state.placing); };
canvas.addEventListener("pointermove", (e) => {
  if (state.mode !== "live" || e.buttons) { state.hoverKerb = null; document.body.classList.remove("overkerb", "kerbhover"); return; }
  state.hoverKerb = kerbAt(e.clientX, e.clientY);
  if (!state.hoverKerb) state.kerbClicked = false;
  document.body.classList.toggle("kerbhover", !!state.hoverKerb);   // the label comes back after leaving the kerb
  document.body.classList.toggle("overkerb", !!state.hoverKerb && !state.kerbClicked);
  $("#kerbtip").style.transform = `translate(${e.clientX + 14}px, ${e.clientY + 16}px)`;
});
canvas.addEventListener("pointerleave", () => { state.hoverKerb = null; document.body.classList.remove("overkerb", "kerbhover"); });
canvas.addEventListener("pointerdown", (e) => { downAt = [e.clientX, e.clientY]; sound.start(); });
canvas.addEventListener("pointerup", (e) => {
  if (!downAt || Math.hypot(e.clientX - downAt[0], e.clientY - downAt[1]) > 5) return;
  downAt = null;
  hideDropin();
  const k = kerbAt(e.clientX, e.clientY);
  if (!k) { if (state.placing) toast("Click one of the amber kerbs"); return; }
  state.kerbClicked = true;
  document.body.classList.remove("overkerb");
  if (state.mode !== "live") return toast("Adding people works in live mode");
  dropSide = k[1];
  setPlacing(false);
  const d = $("#dropin");
  d.style.left = `${e.clientX}px`;
  d.style.top = `${e.clientY}px`;
  d.classList.remove("hidden");
});
function hideDropin() { $("#dropin").classList.add("hidden"); }
document.querySelectorAll("#dropin button").forEach((b) => (b.onclick = () => {
  state.source?.inject(b.dataset.kind, dropSide);
  hideDropin();
  toast(`${b.title} added to the ${dropSide ? "far" : "near"} kerb`);
}));

// Skip to end: run the whole scenario for each signal and show the totals, with soft music.
// "Back" returns to the crossing where it was; "Restart" starts the scenario again.
const RES_ROWS = [
  ["stranded", "Left in the road at red", "people", "low"],
  ["ped_wait_mean_s", "Average wait to cross", "seconds", "low"],
  ["cycles_extended", "Walks given extra time", null, null],
  ["returned_green_s", "Green time given back to cars", "seconds", "high"],
  ["veh_delay_mean_s", "Average delay per car", "seconds", "low"],
];
async function skipToEnd() {
  if (state.mode !== "live" || !state.source) return toast("Skip to end works in live mode");
  const box = $("#results");
  if (!box.classList.contains("hidden")) return;
  state.resumeAfter = state.playing;
  setPlaying(false);
  $("#intro").classList.add("hidden"); clearTimeout(showIntro.settle);
  const metas = state.worlds.map((w) => w.meta);
  $(".res-title").textContent = scenarioText(metas[0])[0];
  $(".res-sub").textContent = "";
  $(".res-table").innerHTML = "";
  $(".res-note").textContent = "";
  $(".res-wait").textContent = "Running the rest of the hour…";
  box.classList.remove("ready", "hidden");
  sound.start();
  sound.duck(true);
  try {
    const res = await state.source.finish();
    if (box.classList.contains("hidden")) return;
    const fmt = (k, v) => (k.endsWith("_s") && v ? (v >= 100 ? Math.round(v) : v.toFixed(1)) : String(v));
    const head = `<tr><th></th>${res.map((r) => `<th>${NAMES[r.controller] || r.controller}</th>`).join("")}</tr>`;
    const rows = RES_ROWS.map(([k, label, unit, better], i) => {
      const vals = res.map((r) => r[k]);
      const best = better && res.length > 1 && new Set(vals).size > 1 ? (better === "low" ? Math.min(...vals) : Math.max(...vals)) : null;
      const cells = res.map((r) => {
        const v = r[k], sub = k === "cycles_extended" ? `of ${r.cycles} walks` : unit;
        return `<td class="${v === best ? "best" : ""}">${fmt(k, v)}<small>${sub}</small></td>`;
      }).join("");
      return `<tr style="transition-delay:${0.15 + i * 0.18}s"><td>${label}</td>${cells}</tr>`;
    }).join("");
    $(".res-table").innerHTML = head + rows;
    const mins = Math.round(res[0].duration_s / 60);
    $(".res-sub").textContent = `${res[0].peds} people crossed in ${mins} minutes` + (res.length > 1 ? ". Same people for both signals." : ".");
    if (state.mine.size) $(".res-note").textContent = "People you added aren't in these totals.";
    requestAnimationFrame(() => box.classList.add("ready"));
  } catch (e) {
    $(".res-wait").textContent = `Couldn't run to the end: ${e.message}`;
  }
}
function closeResults(restart) {
  const box = $("#results");
  if (box.classList.contains("hidden")) return;
  box.classList.add("hidden");
  sound.duck(false);
  if (restart) { start(); setPlaying(true); } else setPlaying(state.resumeAfter);
}
$("#skipEnd").onclick = () => skipToEnd();
$(".res-back").onclick = () => closeResults(false);
$(".res-restart").onclick = () => closeResults(true);

// Drop a replay log on the page to play it (works without the live simulator).
addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", async (e) => {
  e.preventDefault();
  const f = e.dataTransfer.files[0];
  if (!f) return;
  try {
    const log = JSON.parse(await f.text());
    state.logCache = { ...(state.logCache || {}), [f.name]: log };
    if (!state.logs.includes(f.name)) { state.logs.push(f.name); fillLogs(); }
    $("#logsel").value = f.name;
    setModeReplay();
  } catch (err) { toast(`Not a replay log: ${err.message}`, 3000); }
});
function setModeReplay() {
  state.mode = "replay";
  document.querySelectorAll("#mode button").forEach((b) => b.classList.toggle("on", b.dataset.mode === "replay"));
  $("#scenario").classList.add("hidden"); $("#controller").classList.add("hidden"); $("#logsel").classList.remove("hidden");
  $("#addBtn").classList.add("hidden"); $("#skipEnd").classList.add("hidden"); setPlacing(false);
  start();
}

function fillLogs() {
  const sel = $("#logsel");
  const nice = (f) => {
    const m = /^(.*)__(.*)__(.*)\.json$/.exec(f);
    if (m) return `${m[1].replace(/_/g, " ")} · ${LABEL[m[2]] || m[2]}`;
    const s = /^shadow_(.*)_(stub_fixed|fixed|actuated|extend_only|adaptive_A|adaptive_B)_(\w+)\.json$/.exec(f);
    if (s) return `recorded ${s[1].replace(/_/g, " ")} · ${LABEL[s[2]] || s[2]}`;
    return f;
  };
  sel.innerHTML = state.logs.map((f) => `<option value="${f}">${nice(f)}</option>`).join("");
  const def = state.logs.find((f) => f.startsWith(`${state.scenario}__${state.controller}`));
  if (def) sel.value = def;
}

// ------------------------------------------------------------------ boot
async function boot() {
  resize();
  setCam("street");
  setPlaying(true);
  wake();
  try {
    const api = await fetchJSON("api/scenarios.json");
    state.serverUp = true;
    state.engine = api.engine || "server";
    state.scenarios = api.scenarios.map((s) => s.name);
    $("#scenario").innerHTML = state.scenarios.map((n) => `<option value="${n}">${n.replace(/_/g, " ")}</option>`).join("");
    $("#scenario").value = state.scenario;
    $("#controller").innerHTML = api.controllers.map((c) => `<option value="${c}">${LABEL[c] || c}</option>`).join("");
    $("#controller").value = state.controller;
    state.logs = (await fetchJSON("api/logs.json")).logs;
  } catch (e) {
    state.serverUp = false;
  }
  fillLogs();
  const q = new URLSearchParams(location.search);
  if (q.get("cam")) setCam(q.get("cam"));
  if (q.get("compare") === "1") { state.compare = true; $("#compare").classList.add("on"); }
  if (q.get("scenario")) { state.scenario = q.get("scenario"); $("#scenario").value = state.scenario; }
  if (state.engine === "browser" && q.get("mode") !== "replay") {
    // Web build: Python loads in a worker behind the loading screen, then live mode starts.
    const eng = browserEngine((m) => loader.update(m));
    try {
      await eng.whenReady;
      loader.finish();
      setMode("live");
    } catch (e) {
      loader.fail(e.message, () => (state.logs.length ? setModeReplay() : toast("No recorded runs in this build", 4000)));
      if (!loader.active) setModeReplay();
    }
  } else if (state.serverUp && q.get("mode") !== "replay") setMode("live");
  else if (state.engine === "browser") {
    loader.hide();
    browserEngine().whenReady.catch(() => {});   // keep loading Python quietly, so Live works when chosen
    if (state.logs.length) setModeReplay();
  }
  else if (state.logs.length) setModeReplay();
  else toast("Start the server with: python -m crosswalk.live (or drop a replay log here)", 6000);
  requestAnimationFrame(frame);
}
window.__sim = { state, camera, controls, renderer, composer, bokeh, bloom, grade, scrubTo, setCam, setMode, start, sound };
boot();
