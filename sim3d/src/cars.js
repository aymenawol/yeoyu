// Stylised cars: an extruded side profile, dark glass, turning wheels, head and brake lights.
// Motion follows the simulation's vehicle data: queue position, braking, pulling away.
import * as THREE from "three";

const PAINT = ["#3b4250", "#5a5f66", "#8b9097", "#2c2f35", "#6e6a63", "#4a5560", "#a7a9ac", "#3f3a38"];
const LEN = 4.3, WID = 1.78;

function profile() {
  // Side silhouette (x along the car, y up), front at +x.
  const s = new THREE.Shape();
  s.moveTo(-2.15, 0.28);
  s.lineTo(2.1, 0.28);
  s.quadraticCurveTo(2.2, 0.3, 2.18, 0.55);
  s.quadraticCurveTo(2.15, 0.78, 1.5, 0.86);
  s.lineTo(-1.95, 0.9);
  s.quadraticCurveTo(-2.18, 0.86, -2.17, 0.6);
  s.lineTo(-2.15, 0.28);
  return s;
}
function cabin() {
  const s = new THREE.Shape();
  s.moveTo(-1.45, 0.86);
  s.lineTo(0.95, 0.86);
  s.quadraticCurveTo(0.55, 1.36, 0.15, 1.4);
  s.lineTo(-0.95, 1.4);
  s.quadraticCurveTo(-1.35, 1.36, -1.62, 0.86);
  return s;
}
const bodyGeo = new THREE.ExtrudeGeometry(profile(), { depth: WID - 0.16, bevelEnabled: true, bevelThickness: 0.08,
  bevelSize: 0.07, bevelSegments: 4, curveSegments: 10 });
bodyGeo.translate(0, 0, -(WID - 0.16) / 2);
const cabGeo = new THREE.ExtrudeGeometry(cabin(), { depth: WID - 0.42, bevelEnabled: true, bevelThickness: 0.06,
  bevelSize: 0.05, bevelSegments: 3, curveSegments: 10 });
cabGeo.translate(0, 0, -(WID - 0.42) / 2);
const wheelGeo = new THREE.CylinderGeometry(0.33, 0.33, 0.24, 22);
wheelGeo.rotateX(Math.PI / 2);
const hubGeo = new THREE.CylinderGeometry(0.17, 0.17, 0.25, 12);
hubGeo.rotateX(Math.PI / 2);
const lampGeo = new THREE.BoxGeometry(0.06, 0.1, 0.36);
const glass = new THREE.MeshStandardMaterial({ color: "#14171c", roughness: 0.08, metalness: 0.6 });
const tyre = new THREE.MeshStandardMaterial({ color: "#16171a", roughness: 0.9 });
const hub = new THREE.MeshStandardMaterial({ color: "#9a9ea4", roughness: 0.3, metalness: 0.9 });
const headMat = new THREE.MeshStandardMaterial({ color: "#fff4e0", emissive: "#fff1d6", emissiveIntensity: 4, toneMapped: true });

export class Car {
  constructor(id) {
    this.id = id;
    this.root = new THREE.Group();
    this.paint = new THREE.MeshStandardMaterial({ color: PAINT[id % PAINT.length], roughness: 0.32, metalness: 0.55 });
    this.tail = new THREE.MeshStandardMaterial({ color: "#400", emissive: "#ff2a1a", emissiveIntensity: 0.6 });
    const add = (g, m, x = 0, y = 0, z = 0) => {
      const o = new THREE.Mesh(g, m);
      o.position.set(x, y, z);
      o.castShadow = o.receiveShadow = true;
      this.root.add(o);
      return o;
    };
    add(bodyGeo, this.paint);
    add(cabGeo, glass);
    this.wheels = [];
    for (const x of [1.35, -1.35]) for (const z of [0.78, -0.78]) {
      this.wheels.push(add(wheelGeo, tyre, x, 0.33, z));
      add(hubGeo, hub, x, 0.33, z);
    }
    for (const z of [0.6, -0.6]) {
      add(lampGeo, headMat, 2.27, 0.62, z);
      add(lampGeo, this.tail, -2.27, 0.66, z);
    }
    this.x = null;      // front bumper position along the road
    this.v = 0;
    this.stoppedFor = 0;
    this.gone = false;
  }
  // target: front x from the data (or null once it has left the data); vTarget: data speed.
  update(target, vTarget, dt, events, snap = false) {
    if (this.x === null) {
      // New cars drive in from up the road and brake to their place, unless the view was just reset.
      this.x = snap || target === null ? target ?? 0 : target - 45;
      this.v = snap ? vTarget : vTarget > 1 ? vTarget : 9;
    }
    if (target !== null && Math.abs(target - this.x) > 80) {   // a jump (scrub): snap
      this.x = target;
      this.v = vTarget;
    }
    let vDes;
    if (target === null) vDes = 13;
    else {
      const gap = target - this.x;
      vDes = Math.max(0, Math.min(14, vTarget + gap * 1.2));
      if (vTarget < 0.1 && gap < 0.05) vDes = 0;
    }
    const a = Math.max(-6.5, Math.min(2.8, (vDes - this.v) * 2.2));
    const prev = this.v;
    this.v = Math.max(0, this.v + a * dt);
    if (target !== null && vTarget < 0.1 && this.x + this.v * dt > target) { this.x = target; this.v = 0; }
    else this.x += this.v * dt;
    if (this.v < 0.15) this.stoppedFor += dt;
    else {
      if (prev < 0.15 && this.stoppedFor > 0.8 && events) events.push({ type: "engine", car: this });
      this.stoppedFor = 0;
    }
    const braking = this.v < 0.3 || a < -1.2;
    this.tail.emissiveIntensity += ((braking ? 3.2 : 0.7) - this.tail.emissiveIntensity) * Math.min(1, dt * 10);
    for (const w of this.wheels) w.rotation.z -= (this.v * dt) / 0.33;
    if (target === null && this.x > 160) this.gone = true;
  }
  dispose() { this.paint.dispose(); this.tail.dispose(); }
}
export const CAR_LEN = LEN;
