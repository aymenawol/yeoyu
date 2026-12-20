// One crossing and everything in it. Coordinates: metres, y up. Vehicles drive +x on the
// approach lanes (z < 0). The crosswalk spans z = -L/2 (near kerb, side 0) to +L/2 (far kerb,
// side 1) over x = -2..2. The stop line is at x = STOP_X.
import * as THREE from "three";
import { Figure } from "./figures.js";
import { Car, CAR_LEN } from "./cars.js";
import { PedHead, VehHead } from "./signals.js";
import { mergeGeometries } from "three/addons/utils/BufferGeometryUtils.js";

export const STOP_X = -3.6;
const SIDEWALK = 5.5, KERB_H = 0.15, BAND = 2.0;
const FLOOR_SPEED = 0.3;

function hash(n) { const x = Math.sin(n * 91.7 + 13.3) * 43758.5453; return x - Math.floor(x); }

function windowTexture(seed) {
  const c = document.createElement("canvas");
  c.width = 128; c.height = 256;
  const g = c.getContext("2d");
  g.fillStyle = "#000"; g.fillRect(0, 0, 128, 256);
  for (let y = 6; y < 256; y += 16) for (let x = 6; x < 128; x += 14) {
    const r = hash(seed * 1000 + x * 7 + y * 13);
    if (r > 0.74) {
      g.fillStyle = r > 0.95 ? "#ffd9a0" : r > 0.86 ? "#c79a66" : "#7a604a";
      g.fillRect(x, y, 8, 9);
    }
  }
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
}

function skyDome() {
  const m = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, fog: false,
    uniforms: { sunDir: { value: new THREE.Vector3(-0.8, 0.12, -0.55).normalize() } },
    vertexShader: `varying vec3 vDir; void main(){ vDir = normalize(position); gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.0); }`,
    fragmentShader: `varying vec3 vDir; uniform vec3 sunDir;
      void main(){
        float h = clamp(vDir.y, -0.2, 1.0);
        vec3 zenith = vec3(0.06, 0.08, 0.16);
        vec3 mid = vec3(0.30, 0.25, 0.36);
        vec3 horizon = vec3(0.95, 0.55, 0.34);
        vec3 col = mix(horizon, mid, smoothstep(0.0, 0.18, h));
        col = mix(col, zenith, smoothstep(0.18, 0.75, h));
        float s = max(dot(normalize(vDir), sunDir), 0.0);
        col += vec3(1.0, 0.6, 0.35) * (pow(s, 60.0) * 1.6 + pow(s, 6.0) * 0.25);
        if (h < 0.0) col = mix(col, vec3(0.12,0.1,0.12), smoothstep(0.0, -0.15, h));
        gl_FragColor = vec4(col, 1.0);
      }`,
  });
  return new THREE.Mesh(new THREE.SphereGeometry(900, 32, 16), m);
}

export class CrossingWorld {
  constructor(meta, envMap) {
    this.meta = meta;
    this.L = meta.crossing_length_m;
    this.scene = new THREE.Scene();
    this.scene.environment = envMap;
    this.scene.environmentIntensity = 0.32;
    this.scene.fog = new THREE.Fog("#4b3f4f", 70, 380);
    this.figures = new Map();
    this.cars = new Map();
    this.memory = new Map();     // per person: first seen, done time, side, direction
    this.glow = new Map();       // person id -> remaining glow seconds
    this.kerbs = [];
    this.clock = 0;
    this.debugLabels = false;
    this._snap = true;
    this._build();
  }

  _build() {
    const s = this.scene, L = this.L;
    s.add(skyDome());
    const hemi = new THREE.HemisphereLight("#8796c0", "#2b2420", 0.75);
    s.add(hemi);
    const sun = new THREE.DirectionalLight("#ffb27a", 2.6);
    sun.position.set(-70, 22, -48);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    const r = L / 2 + 26;
    Object.assign(sun.shadow.camera, { left: -r - 10, right: r + 10, top: r, bottom: -r, near: 1, far: 220 });
    sun.shadow.bias = -0.0003;
    sun.shadow.normalBias = 0.04;
    sun.shadow.radius = 3;
    s.add(sun, sun.target);
    this.sun = sun;

    const asphalt = new THREE.MeshStandardMaterial({ color: "#2b2d31", roughness: 0.62, metalness: 0.05 });
    const road = new THREE.Mesh(new THREE.PlaneGeometry(420, L), asphalt);
    road.rotation.x = -Math.PI / 2;
    road.receiveShadow = true;
    s.add(road);
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(2000, 2000), new THREE.MeshStandardMaterial({ color: "#26262a", roughness: 0.95 }));
    ground.rotation.x = -Math.PI / 2; ground.position.y = -0.02; ground.receiveShadow = true;
    s.add(ground);

    const concrete = new THREE.MeshStandardMaterial({ color: "#77767a", roughness: 0.88 });
    const kerbMat = new THREE.MeshStandardMaterial({ color: "#8e8d90", roughness: 0.8 });
    for (const side of [0, 1]) {
      const sz = side ? 1 : -1;
      const walk = new THREE.Mesh(new THREE.BoxGeometry(420, KERB_H, SIDEWALK), concrete);
      walk.position.set(0, KERB_H / 2, sz * (L / 2 + SIDEWALK / 2));
      walk.receiveShadow = true;
      s.add(walk);
      const kerb = new THREE.Mesh(new THREE.BoxGeometry(420, KERB_H + 0.01, 0.25), kerbMat);
      kerb.position.set(0, KERB_H / 2, sz * (L / 2 + 0.125));
      kerb.receiveShadow = true;
      s.add(kerb);
      // Invisible click target over the kerb area by the crossing.
      const hit = new THREE.Mesh(new THREE.BoxGeometry(14, 0.4, 4.5), new THREE.MeshBasicMaterial({ visible: false }));
      hit.position.set(0, 0.2, sz * (L / 2 + 2.2));
      hit.userData.side = side;
      s.add(hit);
      this.kerbs.push(hit);
      // Amber patch over the same area: lights up while adding someone, or when the mouse is over it.
      const glow = new THREE.Mesh(new THREE.PlaneGeometry(14, 4.5),
        new THREE.MeshBasicMaterial({ color: "#ffb547", transparent: true, opacity: 0, depthWrite: false }));
      glow.rotation.x = -Math.PI / 2;
      glow.position.set(0, KERB_H + 0.03, sz * (L / 2 + 2.2));
      glow.userData.keep = true;
      glow.visible = false;
      s.add(glow);
      (this.kerbGlow ||= []).push(glow);
      // Tactile paving at the crossing.
      const tactile = new THREE.Mesh(new THREE.BoxGeometry(BAND * 2, 0.012, 0.7),
        new THREE.MeshStandardMaterial({ color: "#9b8a5c", roughness: 0.7 }));
      tactile.position.set(0, KERB_H + 0.006, sz * (L / 2 + 0.6));
      s.add(tactile);
      // Floor LED strip along the kerb edge (as on Korean smart crosswalks): green to walk, red to wait.
      // Shows the walk state from any camera, where the pole heads face across the road.
      const led = new THREE.Mesh(new THREE.BoxGeometry(BAND * 2, 0.03, 0.16),
        new THREE.MeshBasicMaterial({ color: "#ff3b30", toneMapped: false }));
      led.position.set(0, KERB_H + 0.015, sz * (L / 2 + 0.12));
      led.userData.keep = true;
      s.add(led);
      (this.floorLeds ||= []).push(led);
    }

    // Markings.
    const paint = new THREE.MeshStandardMaterial({ color: "#d9d7d2", roughness: 0.55 });
    const yellow = new THREE.MeshStandardMaterial({ color: "#c9a23c", roughness: 0.6 });
    const strip = (w, d, x, z, m = paint) => {
      const o = new THREE.Mesh(new THREE.PlaneGeometry(w, d), m);
      o.rotation.x = -Math.PI / 2; o.position.set(x, 0.006, z); o.receiveShadow = true;
      s.add(o);
    };
    for (let z = -L / 2 + 0.5; z < L / 2 - 0.3; z += 1.0) strip(BAND * 2, 0.5, 0, z + 0.25);   // zebra
    strip(0.45, L / 2 - 0.3, STOP_X - 0.2, -L / 4 - 0.1);                                      // stop line
    strip(0.45, L / 2 - 0.3, -STOP_X + 0.2, L / 4 + 0.1);
    for (const off of [-0.12, 0.12]) strip(420, 0.1, 0, off, yellow);                         // centre
    const lanes = Math.max(1, Math.round(L / 2 / 3.5));
    for (let k = 1; k < lanes; k++) for (const sz of [-1, 1]) {
      const z = sz * (L / 2 - k * (L / 2 / lanes));
      for (let x = -200; x < 200; x += 9) if (x > BAND + 1 || x + 3 < STOP_X) strip(3, 0.12, x + 1.5, z);
    }
    this.laneZ = [0, 1].map((i) => -L / 2 + (L / 2 / lanes) * (i + 0.5));

    // Buildings with lit windows.
    const facade = [0, 1, 2, 3].map((k) => new THREE.MeshStandardMaterial({
      color: ["#3b3c42", "#45464c", "#35363b", "#4e4c4c"][k], roughness: 0.92, emissive: "#ffffff",
      emissiveMap: windowTexture(k), emissiveIntensity: 0.32 }));
    for (const side of [-1, 1]) {
      let x = -200;
      let i = side > 0 ? 50 : 0;
      while (x < 200) {
        const w = 10 + hash(i) * 16, h = 9 + hash(i + 0.5) * 38, d = 12 + hash(i + 0.7) * 10;
        const m = facade[i % 4];
        const g = new THREE.BoxGeometry(w, h, d);
        const uv = g.attributes.uv, rx = Math.max(1, Math.round(w / 9)), ry = Math.max(1, Math.round(h / 16));
        for (let k = 0; k < uv.count; k++) uv.setXY(k, uv.getX(k) * rx, uv.getY(k) * ry);
        const b = new THREE.Mesh(g, m);
        b.position.set(x + w / 2, h / 2, side * (L / 2 + SIDEWALK + 2 + d / 2 + hash(i + 0.9) * 3));
        b.castShadow = b.receiveShadow = true;
        s.add(b);
        x += w + 1.5 + hash(i + 0.3) * 4;
        i++;
      }
    }

    // Street lights and trees along the sidewalks.
    const poleMat = new THREE.MeshStandardMaterial({ color: "#3d4045", roughness: 0.5, metalness: 0.6 });
    const lampMat = new THREE.MeshStandardMaterial({ color: "#fff", emissive: "#ffcf8f", emissiveIntensity: 5 });
    const trunk = new THREE.MeshStandardMaterial({ color: "#3a332d", roughness: 0.9 });
    const leaf = new THREE.MeshStandardMaterial({ color: "#56614f", roughness: 0.95, flatShading: true });
    for (const side of [-1, 1]) {
      for (let x = -96; x <= 96; x += 24) {
        const px = x + (side > 0 ? 12 : 0);
        if (Math.abs(px) < 5) continue;
        const z = side * (L / 2 + 0.8);
        const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.12, 8, 10), poleMat);
        pole.position.set(px, 4, z); pole.castShadow = true; s.add(pole);
        const arm = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.1, 2.2), poleMat);
        arm.position.set(px, 7.9, z - side * 1.0); s.add(arm);
        const lamp = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.12, 0.8), lampMat);
        lamp.position.set(px, 7.8, z - side * 2.0); s.add(lamp);
        if (Math.abs(px) < 30) {
          const pl = new THREE.PointLight("#ffc98a", 60, 30, 2);
          pl.position.set(px, 7.4, z - side * 2.0); s.add(pl);
        }
      }
      for (let x = -108; x <= 108; x += 13) {
        if (Math.abs(x) < 9) continue;
        const z = side * (L / 2 + SIDEWALK - 1.2);
        const t = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.18, 2.6, 8), trunk);
        t.position.set(x, 1.3 + KERB_H, z); t.castShadow = true; s.add(t);
        const c = new THREE.Mesh(new THREE.IcosahedronGeometry(1.5 + hash(x + side) * 0.6, 1), leaf);
        c.position.set(x, 3.6 + KERB_H, z); c.castShadow = true; c.receiveShadow = true; s.add(c);
      }
    }

    // Signals: each pedestrian head faces the people waiting on the opposite kerb.
    this.pedHeads = [
      new PedHead(s, new THREE.Vector3(BAND + 0.6, KERB_H, -L / 2 - 0.55), 0),
      new PedHead(s, new THREE.Vector3(-BAND - 0.6, KERB_H, L / 2 + 0.55), Math.PI),
    ];
    this.vehHeads = [new VehHead(s, new THREE.Vector3(BAND + 5.5, KERB_H, -L / 2 - 0.9), 0, L / 2 - 1)];
    for (const h of [...this.pedHeads, ...this.vehHeads]) h.g.userData.keep = true;
    this._mergeStatic();
  }

  // Merge the static scenery by material so the frame costs tens of draw calls, not hundreds.
  _mergeStatic() {
    const s = this.scene, groups = new Map(), drop = [];
    s.updateMatrixWorld(true);
    const visit = (o) => {
      if (o.userData.keep) return;
      if (o.isMesh && o.material.visible !== false && !o.material.isShaderMaterial) {
        const key = `${o.material.uuid}|${o.castShadow}|${o.receiveShadow}`;
        if (!groups.has(key)) groups.set(key, { mat: o.material, cast: o.castShadow, recv: o.receiveShadow, geos: [] });
        let g = o.geometry.index ? o.geometry.toNonIndexed() : o.geometry.clone();
        for (const name of Object.keys(g.attributes)) if (!["position", "normal", "uv"].includes(name)) g.deleteAttribute(name);
        g.applyMatrix4(o.matrixWorld);
        groups.get(key).geos.push(g);
        drop.push(o);
      }
      for (const c of o.children) visit(c);
    };
    visit(s);
    for (const o of drop) { o.parent.remove(o); o.geometry.dispose(); }
    for (const { mat, cast, recv, geos } of groups.values()) {
      const m = new THREE.Mesh(geos.length > 1 ? mergeGeometries(geos) : geos[0], mat);
      m.castShadow = cast; m.receiveShadow = recv; m.matrixAutoUpdate = false;
      s.add(m);
      if (geos.length > 1) geos.forEach((g) => g.dispose());
    }
  }

  // ---------------------------------------------------------------- people
  _pose(p, tick, t) {
    const L = this.L, mem = this._mem(p, t);
    const sz = p.side ? 1 : -1;
    const kerbZ = sz * (L / 2);
    const waitZ = kerbZ + sz * (0.6 + 1.3 * hash(p.id));
    const lat = p.lat_m * 1.1;
    let x, z, heading;
    if (p.zone === "approach") {
      const toK = p.to_kerb_m ?? 0;
      const laneZ = kerbZ + sz * (2.4 + 1.6 * hash(p.id + 2));
      x = lat + mem.dir * toK;
      z = waitZ + (laneZ - waitZ) * Math.min(1, toK / 3);
      heading = Math.atan2(-mem.dir, 0);
    } else if (p.zone === "waiting_near" || p.zone === "waiting_far") {
      x = lat; z = waitZ; heading = p.side ? Math.PI : 0;
    } else if (p.zone === "crosswalk") {
      x = lat; z = p.side ? L / 2 - p.pos_m : -L / 2 + p.pos_m; heading = p.side ? Math.PI : 0;
    } else {
      if (mem.doneT === null) mem.doneT = t;
      const away = (t - mem.doneT) * (p.speed_mps || mem.speed || 1.2);
      const farZ = -kerbZ - sz * (1.2 + 1.5 * hash(p.id + 4));
      x = lat + mem.dir2 * away;
      z = farZ;
      heading = Math.atan2(mem.dir2, 0);
    }
    if (p.speed_mps > 0) mem.speed = p.speed_mps;
    return { x, z, heading };
  }

  _mem(p, t) {
    let m = this.memory.get(p.id);
    if (!m) {
      m = { first: t, doneT: null, dir: hash(p.id + 7) > 0.5 ? 1 : -1, dir2: hash(p.id + 9) > 0.5 ? 1 : -1,
            speed: p.speed_mps || 1.2, lastSeen: t, side: p.side, kind: p.kind };
      this.memory.set(p.id, m);
    }
    m.lastSeen = t;
    return m;
  }

  // Seconds this person needs against the pedestrian time left.
  _willNotMake(p, tick) {
    if (p.zone !== "crosswalk") return false;
    const need = (this.L - p.pos_m) / Math.max(p.speed_mps, FLOOR_SPEED);
    let left = 0;
    if (tick.phase === "WALK") left = tick.time_left_s + this.meta.clear_s;
    else if (tick.phase === "CLEARANCE") left = tick.time_left_s;
    else return true;
    return need > left + 0.05;
  }

  // a, b: ticks to interpolate; alpha in 0..1; t: sim time; dtReal: wall seconds.
  // evTicks: every tick passed since the last frame, so no event is skipped at high speed.
  update(a, b, alpha, t, dtSim, dtReal, out, evTicks = null) {
    this.clock += dtReal;
    const tick = alpha < 0.5 ? a : b;
    this.tick = tick;
    // Signals.
    const ph = tick.phase;
    const pedState = ph === "WALK" ? "walk" : ph === "CLEARANCE" ? "flash" : "dont";
    const lerpLeft = a.phase === b.phase ? a.time_left_s + (b.time_left_s - a.time_left_s) * alpha : tick.time_left_s;
    const count = ph === "WALK" ? Math.ceil(lerpLeft + this.meta.clear_s) : ph === "CLEARANCE" ? Math.ceil(lerpLeft) : null;
    for (const h of this.pedHeads) h.set(pedState, count, t);
    const flashOn = pedState !== "flash" || (t % 1) < 0.5;
    const ledCol = pedState === "dont" ? 0xc4241b : flashOn ? 0x2bea6a : 0x0b2a16;
    for (const led of this.floorLeds || []) led.material.color.setHex(ledCol);
    const veh = ph === "VEH_GREEN" ? "green" : ph === "VEH_YELLOW" ? "yellow" : "red";
    for (const h of this.vehHeads) h.set(veh);
    if (this._lastPhase !== ph) { out.push({ type: "phase", phase: ph, prev: this._lastPhase }); this._lastPhase = ph; }

    // Events of every tick passed since the last frame.
    for (const e of (evTicks || []).flatMap((k) => k.events || [])) {
      if (e.kind === "extension") {
        const m = /ped (\d+)/.exec(e.reason);
        if (m) { this.glow.set(+m[1], 4.0); out.push({ type: "extension", id: +m[1] }); }
      }
      if (e.kind === "stranded") out.push({ type: "stranded" });
    }
    for (const [id, g] of this.glow) { const v = g - dtSim; if (v <= 0) this.glow.delete(id); else this.glow.set(id, v); }

    // People.
    const bById = new Map(b.peds.map((p) => [p.id, p]));
    const seen = new Set();
    for (const pa of a.peds) {
      const pb = bById.get(pa.id) || pa;
      const A = this._pose(pa, a, t), B = this._pose(pb, b, t);
      let dx = B.x - A.x, dz = B.z - A.z;
      if (Math.hypot(dx, dz) > 4) { dx = 0; dz = 0; }
      const tx = A.x + dx * alpha, tz = A.z + dz * alpha;
      this._placeFigure(pa, tx, tz, alpha < 0.5 ? A.heading : B.heading, pa.speed_mps, tick, dtReal, dtSim, out, 1);
      seen.add(pa.id);
    }
    // People who left the data keep walking away and fade.
    for (const [id, f] of this.figures) {
      if (seen.has(id)) continue;
      const mem = this.memory.get(id);
      if (!mem || mem.doneT === null || t < mem.doneT || t - mem.doneT > 7) { this._removeFigure(id); continue; }
      const p = { id, zone: "done", side: mem.side, lat_m: f.userLat ?? 0, speed_mps: mem.speed, kind: mem.kind, pos_m: this.L };
      const pose = this._pose(p, tick, t);
      const fade = Math.max(0, Math.min(1, (7 - (t - mem.doneT)) / 2.5));
      this._placeFigure(p, pose.x, pose.z, pose.heading, mem.speed, tick, dtReal, dtSim, out, fade);
    }

    // Cars.
    const vSeen = new Set();
    const vb = new Map(b.vehicles.map((v) => [v.id, v]));
    for (const va of a.vehicles) {
      const vbb = vb.get(va.id) || va;
      const pos = va.pos_m + (vbb.pos_m - va.pos_m) * alpha;
      let car = this.cars.get(va.id);
      if (!car) { car = new Car(va.id); this.cars.set(va.id, car); this.scene.add(car.root); }
      car.lane = va.lane;
      car.update(STOP_X + pos, vbb.speed_mps, Math.max(dtSim, 0), out, this._snap);
      vSeen.add(va.id);
    }
    for (const [id, car] of this.cars) {
      if (!vSeen.has(id)) car.update(null, 13, Math.max(dtSim, 0), out);
      if (car.gone || (dtSim < 0 && !vSeen.has(id))) { this.scene.remove(car.root); car.dispose(); this.cars.delete(id); continue; }
      const z = this.laneZ[car.lane ?? 0];
      car.root.position.set(car.x - CAR_LEN / 2, 0, z);
    }
    this._snap = false;
  }

  _placeFigure(p, x, z, heading, speed, tick, dtReal, dtSim, out, opacity) {
    let f = this.figures.get(p.id);
    if (!f) {
      f = new Figure(p.id, p.kind, this.aids?.get(p.id));
      f.userLat = p.lat_m;
      f.root.position.set(x, this._groundY(z), z);
      f.root.rotation.y = heading;
      this.figures.set(p.id, f);
      this.scene.add(f.root);
      f.fadeIn = 0;
    }
    const r = f.root;
    const nx = x, nz = z;
    const jump = Math.hypot(nx - r.position.x, nz - r.position.z);
    let dist = 0;
    if (jump > 3 || dtSim < 0) { r.position.set(nx, this._groundY(nz), nz); }
    else {
      const k = Math.min(1, dtReal * 9);
      const px = r.position.x, pz = r.position.z;
      r.position.x += (nx - px) * k;
      r.position.z += (nz - pz) * k;
      r.position.y = this._groundY(r.position.z);
      dist = Math.hypot(r.position.x - px, r.position.z - pz);
    }
    let dy = heading - r.rotation.y;
    dy = Math.atan2(Math.sin(dy), Math.cos(dy));
    r.rotation.y += dy * Math.min(1, dtReal * 6);
    const sp = dtReal > 0 && dtSim > 0 ? Math.min(3, dist / Math.max(dtSim, 1e-3)) : 0;
    const footfall = f.animate(dist, speed > 0.05 ? sp || speed : 0, dtReal);
    if (footfall && dist > 0) out.push({ type: "step", x: r.position.x, z: r.position.z, kind: p.kind });
    f.fadeIn = Math.min(1, f.fadeIn + dtReal * 1.5);
    const red = this._willNotMake(p, tick) ? 1 : 0;
    const glow = this.glow.has(p.id) ? Math.min(1, this.glow.get(p.id) / 1.2) : 0;
    f.setLook(red, glow, Math.min(opacity, f.fadeIn));
    // For the on-screen tracking boxes (overlay.js).
    const mem = this.memory.get(p.id);
    let need = null, left = null;
    if (p.zone === "crosswalk" && p.speed_mps > 0.05) {
      need = (this.L - p.pos_m) / p.speed_mps;
      left = tick.phase === "WALK" ? tick.time_left_s + this.meta.clear_s : tick.phase === "CLEARANCE" ? tick.time_left_s : 0;
    }
    f.info = { zone: p.zone, speed: p.speed_mps > 0.05 ? p.speed_mps : mem?.speed ?? 0, red: !!red && p.zone === "crosswalk",
               glow: this.glow.has(p.id), need, left, opacity: Math.min(opacity, f.fadeIn), kind: p.kind };
    if (this.debugLabels) this._label(f, p);
    else if (f.label) f.label.visible = false;
  }

  _groundY(z) { return Math.abs(z) > this.L / 2 + 0.2 ? KERB_H : 0; }

  _label(f, p) {
    if (!f.label) {
      const c = document.createElement("canvas"); c.width = 128; c.height = 48;
      const tex = new THREE.CanvasTexture(c);
      f.label = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, transparent: true }));
      f.label.scale.set(0.9, 0.34, 1);
      f.label.position.y = 2.15;
      f.label.renderOrder = 10;
      f.label.userData = { c, tex, text: "" };
      f.root.add(f.label);
    }
    f.label.visible = true;
    const text = p.zone === "crosswalk" || p.zone === "approach" ? `${p.speed_mps.toFixed(2)} m/s` : p.zone.startsWith("waiting") ? "waiting" : "";
    const u = f.label.userData;
    if (text !== u.text) {
      const g = u.c.getContext("2d");
      g.clearRect(0, 0, 128, 48);
      if (text) {
        g.fillStyle = "rgba(10,12,16,0.75)"; g.beginPath(); g.roundRect(4, 6, 120, 36, 10); g.fill();
        g.fillStyle = "#e9e6e1"; g.font = "600 20px Segoe UI, sans-serif"; g.textAlign = "center"; g.textBaseline = "middle";
        g.fillText(text, 64, 25);
      }
      u.text = text; u.tex.needsUpdate = true;
    }
  }

  _removeFigure(id) {
    const f = this.figures.get(id);
    if (!f) return;
    this.scene.remove(f.root);
    f.dispose();
    this.figures.delete(id);
  }

  reset() {
    for (const id of [...this.figures.keys()]) this._removeFigure(id);
    for (const [id, car] of this.cars) { this.scene.remove(car.root); car.dispose(); }
    this.cars.clear();
    this.memory.clear();
    this.glow.clear();
    this._lastTickT = null;
    this._lastPhase = undefined;
    this._snap = true;
  }

  // level per side, 0..1; pulses so it reads as "you can click here".
  setKerbGlow(levels, time) {
    this.kerbGlow?.forEach((g, i) => {
      const lv = levels[i] || 0;
      g.visible = lv > 0.01;
      g.material.opacity = lv * (0.22 + 0.12 * Math.sin(time * 4.5));
    });
  }

  dispose() {
    this.reset();
    this.scene.traverse((o) => {
      if (o.geometry && !o.geometry.userData?.shared) o.geometry.dispose?.();
      if (o.material) for (const m of [].concat(o.material)) { m.map?.dispose?.(); m.emissiveMap?.dispose?.(); m.dispose?.(); }
    });
  }
}
