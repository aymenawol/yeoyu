// Stylised, faceless figures built from capsules on a joint hierarchy (a hand-made rig),
// with a procedural walk cycle whose cadence and stride follow the person's real speed.
import * as THREE from "three";

const CLOTH = ["#9aa0a6", "#7d848c", "#b3ada4", "#6c7078", "#a39e95", "#888c92", "#5f646b", "#c0bbb3"];
const SKIN = "#cfcac3";
const geo = {
  head: new THREE.SphereGeometry(0.105, 20, 14),
  torso: new THREE.CapsuleGeometry(0.15, 0.3, 6, 14),
  pelvis: new THREE.CapsuleGeometry(0.13, 0.08, 6, 12),
  upperArm: new THREE.CapsuleGeometry(0.045, 0.22, 4, 8),
  foreArm: new THREE.CapsuleGeometry(0.04, 0.2, 4, 8),
  thigh: new THREE.CapsuleGeometry(0.065, 0.32, 4, 10),
  shin: new THREE.CapsuleGeometry(0.052, 0.33, 4, 10),
  foot: new THREE.BoxGeometry(0.09, 0.06, 0.22),
  stick: new THREE.CylinderGeometry(0.012, 0.012, 1, 6),
  wheel: new THREE.TorusGeometry(0.3, 0.025, 8, 28),
  caster: new THREE.CylinderGeometry(0.06, 0.06, 0.04, 12),
  phone: new THREE.BoxGeometry(0.07, 0.13, 0.01),
  ring: new THREE.RingGeometry(0.34, 0.46, 40),
};
geo.ring.rotateX(-Math.PI / 2);
const metal = new THREE.MeshStandardMaterial({ color: "#8d9198", roughness: 0.35, metalness: 0.8 });
const dark = new THREE.MeshStandardMaterial({ color: "#25282d", roughness: 0.6 });
const phoneMat = new THREE.MeshStandardMaterial({ color: "#111", emissive: "#9fd8ff", emissiveIntensity: 1.4 });
export const RED = new THREE.Color("#ff3b30");
export const ACCENT = new THREE.Color("#4fe3c1");

function mesh(g, m, parent, y = 0) {
  const o = new THREE.Mesh(g, m);
  o.castShadow = true;
  o.receiveShadow = true;
  o.position.y = y;
  parent.add(o);
  return o;
}
function pivot(parent, x, y, z = 0) {
  const p = new THREE.Group();
  p.position.set(x, y, z);
  parent.add(p);
  return p;
}
function hash(n) { const x = Math.sin(n * 127.1) * 43758.5453; return x - Math.floor(x); }

export class Figure {
  constructor(id, kind, aid = null) {
    this.id = id;
    this.kind = kind;
    this.root = new THREE.Group();
    this.phase = hash(id) * Math.PI * 2;
    this.walkAmt = 0;
    this.yaw = 0;
    this.red = 0;
    this.glow = 0;
    this.opacity = 1;
    this.wheelchair = aid === "wheelchair" || (kind === "mobility_aid" && !aid && id % 2 === 0);
    this.rollator = kind === "mobility_aid" && !this.wheelchair;
    this.cane = aid === "cane" || (kind === "older" && id % 3 === 0);
    this.scale = kind === "child" ? 0.6 + 0.08 * hash(id + 3) : 0.94 + 0.12 * hash(id + 5);
    const tone = kind === "group" ? CLOTH[2 + (id % 3) * 2] : CLOTH[Math.floor(hash(id + 1) * CLOTH.length)];
    this.cloth = new THREE.MeshStandardMaterial({ color: tone, roughness: 0.85, metalness: 0, transparent: true });
    this.skin = new THREE.MeshStandardMaterial({ color: SKIN, roughness: 0.7, metalness: 0, transparent: true });
    this.legs = new THREE.MeshStandardMaterial({ color: new THREE.Color(tone).multiplyScalar(0.62), roughness: 0.9,
                                                 transparent: true });
    this.mats = [this.cloth, this.skin, this.legs];
    this.baseColors = this.mats.map((m) => m.color.clone());
    this._build();
    this.ringMat = new THREE.MeshBasicMaterial({ color: ACCENT, transparent: true, opacity: 0, depthWrite: false,
                                                 blending: THREE.AdditiveBlending, toneMapped: false });
    this.ring = new THREE.Mesh(geo.ring, this.ringMat);
    this.ring.position.y = 0.02;
    this.ring.renderOrder = 2;
    this.root.add(this.ring);
    this.root.scale.setScalar(this.scale);
  }

  _build() {
    const r = this.root;
    this.body = pivot(r, 0, 0);
    const seated = this.wheelchair;
    const hipY = seated ? 0.52 : 0.9;
    this.pelvis = pivot(this.body, 0, hipY);
    mesh(geo.pelvis, this.legs, this.pelvis, 0.02).rotation.z = Math.PI / 2;
    this.spine = pivot(this.pelvis, 0, 0.06);
    mesh(geo.torso, this.cloth, this.spine, 0.26);
    this.neck = pivot(this.spine, 0, 0.52);
    this.head = mesh(geo.head, this.skin, this.neck, 0.1);
    const arm = (sx) => {
      const sh = pivot(this.spine, sx * 0.2, 0.44);
      mesh(geo.upperArm, this.cloth, sh, -0.15);
      const el = pivot(sh, 0, -0.3);
      mesh(geo.foreArm, this.skin, el, -0.13);
      el.rotation.x = -0.25;
      return { sh, el };
    };
    this.armL = arm(1);
    this.armR = arm(-1);
    const leg = (sx) => {
      const hip = pivot(this.pelvis, sx * 0.095, -0.02);
      mesh(geo.thigh, this.legs, hip, -0.21);
      const knee = pivot(hip, 0, -0.42);
      mesh(geo.shin, this.legs, knee, -0.2);
      const foot = mesh(geo.foot, dark, knee, -0.42);
      foot.position.z = 0.05;
      return { hip, knee };
    };
    this.legL = leg(1);
    this.legR = leg(-1);

    if (seated) this._buildWheelchair();
    if (this.rollator) this._buildRollator();
    if (this.cane) {
      this.caneMesh = mesh(geo.stick, metal, this.armR.el, -0.5);
      this.caneMesh.scale.y = 0.85;
    }
    if (this.kind === "older") this.spine.rotation.x = 0.16;
    if (this.kind === "distracted") {
      this.neck.rotation.x = 0.45;
      this.armR.sh.rotation.x = -0.5;
      this.armR.el.rotation.x = -1.35;
      const ph = mesh(geo.phone, phoneMat, this.armR.el, -0.27);
      ph.rotation.x = -0.9;
      ph.position.z = 0.04;
      this.phoneArm = true;
    }
  }

  _buildWheelchair() {
    // Seated pose: thighs forward, shins down; big wheels at the sides, casters in front.
    this.legL.hip.rotation.x = this.legR.hip.rotation.x = -Math.PI / 2;
    this.legL.knee.rotation.x = this.legR.knee.rotation.x = Math.PI / 2;
    this.chair = pivot(this.root, 0, 0);
    this.wheels = [];
    for (const sx of [1, -1]) {
      const w = mesh(geo.wheel, metal, this.chair, 0.3);
      w.position.x = sx * 0.3;
      w.rotation.y = Math.PI / 2;
      this.wheels.push(w);
      const c = mesh(geo.caster, dark, this.chair, 0.06);
      c.position.set(sx * 0.22, 0.06, 0.42);
      c.rotation.z = Math.PI / 2;
    }
    const seat = mesh(new THREE.BoxGeometry(0.46, 0.05, 0.44), dark, this.chair, 0.5);
    seat.position.z = 0.08;
    const back = mesh(new THREE.BoxGeometry(0.46, 0.45, 0.04), dark, this.chair, 0.75);
    back.position.z = -0.16;
  }

  _buildRollator() {
    this.frame = pivot(this.root, 0, 0, 0.45);
    for (const [x, z] of [[0.24, 0.18], [-0.24, 0.18], [0.24, -0.12], [-0.24, -0.12]]) {
      const s = mesh(geo.stick, metal, this.frame, 0.43);
      s.position.set(x, 0.43, z);
      s.scale.y = 0.86;
      const c = mesh(geo.caster, dark, this.frame, 0.06);
      c.position.set(x, 0.06, z);
      c.rotation.z = Math.PI / 2;
    }
    const bar = mesh(geo.stick, metal, this.frame, 0.86);
    bar.rotation.z = Math.PI / 2;
    bar.scale.y = 0.5;
    bar.position.z = -0.12;
    this.armL.sh.rotation.x = this.armR.sh.rotation.x = -0.55;
    this.armL.el.rotation.x = this.armR.el.rotation.x = -0.6;
    this.spine.rotation.x = 0.22;
  }

  // dist: metres moved this frame; speed: m/s; dtReal for blending. Returns true on a footfall.
  animate(dist, speed, dtReal) {
    const moving = speed > 0.05;
    this.walkAmt += ((moving ? 1 : 0) - this.walkAmt) * Math.min(1, dtReal * 6);
    let footfall = false;
    if (this.wheelchair) {
      for (const w of this.wheels) w.rotation.x += dist / 0.3;
      const push = Math.sin(this.phase);
      this.phase += dist / 0.9 * Math.PI * 2;
      this.armL.sh.rotation.x = this.armR.sh.rotation.x = -0.3 - 0.45 * this.walkAmt * (0.5 + 0.5 * push);
      this.armL.el.rotation.x = this.armR.el.rotation.x = -0.6;
      if (this.walkAmt < 0.5) this.armL.sh.rotation.x = this.armR.sh.rotation.x = -0.45;
      return false;
    }
    // One gait cycle (two steps) covers more ground at higher speed.
    const cycle = (0.95 + 0.42 * Math.min(speed, 2.2)) * this.scale;
    const before = this.phase;
    this.phase += (dist / cycle) * Math.PI * 2;
    if (Math.floor(before / Math.PI) !== Math.floor(this.phase / Math.PI)) footfall = true;
    const s = Math.sin(this.phase), c = Math.cos(this.phase);
    const amp = this.walkAmt * Math.min(0.62, 0.18 + 0.3 * speed) * (this.rollator ? 0.55 : 1);
    this.legL.hip.rotation.x = -amp * s;
    this.legR.hip.rotation.x = amp * s;
    this.legL.knee.rotation.x = this.walkAmt * Math.max(0, -c) * amp * 1.6 + 0.04;
    this.legR.knee.rotation.x = this.walkAmt * Math.max(0, c) * amp * 1.6 + 0.04;
    if (!this.rollator) {
      this.armL.sh.rotation.x = amp * 0.75 * s;
      if (!this.phoneArm && !this.cane) this.armR.sh.rotation.x = -amp * 0.75 * s;
      if (this.cane) this.armR.sh.rotation.x = -0.12 - amp * 0.4 * s;
    }
    this.body.position.y = this.walkAmt * 0.025 * Math.abs(c) * (0.5 + speed * 0.4);
    // Idle: slow breathing sway.
    const tIdle = performance.now() / 1000 + this.id;
    this.spine.rotation.z = (1 - this.walkAmt) * 0.015 * Math.sin(tIdle * 0.9);
    return footfall;
  }

  // red: 0..1 "will not make it"; glow: 0..1 "the system gave them time"; opacity: fade in and out.
  setLook(red, glow, opacity) {
    this.red += (red - this.red) * 0.15;
    this.glow = glow;
    this.opacity = opacity;
    for (let i = 0; i < this.mats.length; i++) {
      const m = this.mats[i];
      m.color.copy(this.baseColors[i]).lerp(RED, this.red * (i === 1 ? 0.35 : 0.8));
      m.emissive.copy(RED).multiplyScalar(this.red * 0.55).lerp(ACCENT, Math.min(1, glow) * 0.6);
      m.emissiveIntensity = 0.25 + 0.9 * Math.max(this.red, glow * 0.8);
      m.opacity = opacity;
      m.depthWrite = opacity > 0.98;
    }
    this.ringMat.opacity = Math.min(1, glow) * 0.9 * opacity;
    this.ring.visible = this.ringMat.opacity > 0.01;
    this.root.visible = opacity > 0.01;
  }

  dispose() {
    for (const m of [...this.mats, this.ringMat]) m.dispose();
  }
}
