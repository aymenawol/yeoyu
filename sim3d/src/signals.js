// Signal hardware: pedestrian heads (hand, walking figure, countdown) and a vehicle head.
import * as THREE from "three";

function canvasTex(w, h, draw) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 4;
  return t;
}
const HAND = canvasTex(128, 128, (g) => {
  g.fillStyle = "#000"; g.fillRect(0, 0, 128, 128);
  g.fillStyle = "#ff9a3c";
  g.beginPath(); g.roundRect(38, 52, 52, 58, 16); g.fill();
  for (const [x, h] of [[40, 44], [53, 52], [66, 54], [79, 46]]) { g.beginPath(); g.roundRect(x, 108 - 58 - h + 40, 10, h, 5); g.fill(); }
  g.beginPath(); g.roundRect(20, 66, 26, 11, 5); g.fill();
});
const WALKER = canvasTex(128, 128, (g) => {
  g.fillStyle = "#000"; g.fillRect(0, 0, 128, 128);
  g.fillStyle = "#eef3ff"; g.strokeStyle = "#eef3ff"; g.lineCap = "round"; g.lineWidth = 11;
  g.beginPath(); g.arc(66, 24, 10, 0, Math.PI * 2); g.fill();
  const line = (pts) => { g.beginPath(); g.moveTo(...pts[0]); for (const p of pts.slice(1)) g.lineTo(...p); g.stroke(); };
  line([[64, 40], [58, 74]]);
  line([[58, 74], [44, 92], [38, 112]]);
  line([[58, 74], [72, 94], [82, 112]]);
  line([[63, 46], [46, 60], [42, 72]]);
  line([[63, 46], [78, 58], [88, 62]]);
});

const housing = new THREE.MeshStandardMaterial({ color: "#1d2024", roughness: 0.55, metalness: 0.4 });
const poleMat = new THREE.MeshStandardMaterial({ color: "#4a4e54", roughness: 0.45, metalness: 0.7 });
const visor = new THREE.MeshStandardMaterial({ color: "#121416", roughness: 0.7, side: THREE.DoubleSide });

function lens(tex, color) {
  return new THREE.MeshStandardMaterial({ color: "#050505", emissive: color, emissiveMap: tex, emissiveIntensity: 0.04,
                                          roughness: 0.25, metalness: 0.1 });
}

export class PedHead {
  constructor(parent, pos, yaw) {
    this.g = new THREE.Group();
    this.g.position.copy(pos);
    this.g.rotation.y = yaw;
    parent.add(this.g);
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.09, 3.6, 14), poleMat);
    pole.position.y = 1.8; pole.castShadow = true;
    this.g.add(pole);
    const box = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.9, 0.26), housing);
    box.position.set(0, 2.85, 0.2); box.castShadow = true;
    this.g.add(box);
    this.handMat = lens(HAND, "#ffffff");
    this.walkMat = lens(WALKER, "#ffffff");
    const plane = new THREE.PlaneGeometry(0.34, 0.34);
    const hand = new THREE.Mesh(plane, this.handMat); hand.position.set(0, 3.06, 0.335);
    const walk = new THREE.Mesh(plane, this.walkMat); walk.position.set(0, 2.66, 0.335);
    this.g.add(hand, walk);
    for (const y of [3.25, 2.85]) {
      const v = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.18, 16, 1, true, -Math.PI / 2, Math.PI), visor);
      v.rotation.x = Math.PI / 2; v.rotation.z = Math.PI; v.position.set(0, y - 0.02, 0.42); v.scale.set(1, 1, 0.5);
      this.g.add(v);
    }
    // Countdown display under the head.
    this.cdCanvas = document.createElement("canvas");
    this.cdCanvas.width = 256; this.cdCanvas.height = 128;
    this.cdTex = new THREE.CanvasTexture(this.cdCanvas);
    this.cdTex.colorSpace = THREE.SRGBColorSpace;
    this.cdMat = new THREE.MeshStandardMaterial({ color: "#050505", emissive: "#ffffff", emissiveMap: this.cdTex,
                                                  emissiveIntensity: 2.2, roughness: 0.3 });
    const cdBox = new THREE.Mesh(new THREE.BoxGeometry(0.42, 0.26, 0.2), housing);
    cdBox.position.set(0, 2.24, 0.18); this.g.add(cdBox);
    const cd = new THREE.Mesh(new THREE.PlaneGeometry(0.36, 0.18), this.cdMat);
    cd.position.set(0, 2.24, 0.285); this.g.add(cd);
    this.shown = null;
    this.setCount(null);
  }
  setCount(n) {
    if (n === this.shown) return;
    this.shown = n;
    const g = this.cdCanvas.getContext("2d");
    g.fillStyle = "#000"; g.fillRect(0, 0, 256, 128);
    g.fillStyle = "#1a0d05"; g.font = "bold 112px Consolas, monospace"; g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText("88", 128, 68);
    if (n !== null) { g.fillStyle = "#ff9a3c"; g.fillText(String(n).padStart(2, " "), 128, 68); }
    this.cdTex.needsUpdate = true;
  }
  // state: "walk" | "flash" | "dont"; count: seconds or null; clock: seconds for flashing.
  set(state, count, clock) {
    const on = 2.6, off = 0.03;
    this.walkMat.emissiveIntensity = state === "walk" ? on : off;
    const flashOn = state === "flash" ? (clock % 1) < 0.5 : state === "dont";
    this.handMat.emissiveIntensity = flashOn ? on : off;
    this.setCount(count);
  }
}

export class VehHead {
  constructor(parent, pos, yaw, armLen = 0) {
    this.g = new THREE.Group();
    this.g.position.copy(pos);
    this.g.rotation.y = yaw;
    parent.add(this.g);
    const h = 6.2;
    const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.14, h, 16), poleMat);
    pole.position.y = h / 2; pole.castShadow = true;
    this.g.add(pole);
    let hx = 0;
    if (armLen > 0) {
      const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.09, armLen, 12), poleMat);
      arm.rotation.z = Math.PI / 2; arm.position.set(0, h - 0.4, 0);
      arm.position.z = armLen / 2; arm.rotation.set(Math.PI / 2, 0, 0); arm.castShadow = true;
      this.g.add(arm);
      hx = armLen - 0.6;
    }
    const mk = (z, y) => {
      const box = new THREE.Mesh(new THREE.BoxGeometry(0.3, 1.0, 0.38), housing);
      box.position.set(-0.05, y, z); box.castShadow = true;
      this.g.add(box);
      const cols = ["#ff2a1a", "#ffb020", "#2dff8a"];
      return cols.map((c, i) => {
        const m = new THREE.MeshStandardMaterial({ color: "#060606", emissive: c, emissiveIntensity: 0.04, roughness: 0.2 });
        const l = new THREE.Mesh(new THREE.CircleGeometry(0.11, 24), m);
        l.position.set(-0.205, y + 0.3 - i * 0.3, z); l.rotation.y = -Math.PI / 2;
        this.g.add(l);
        return m;
      });
    };
    this.sets = [mk(0, 3.2)];
    if (armLen > 0) this.sets.push(mk(hx, h - 0.95));
  }
  set(color) {
    const idx = { red: 0, yellow: 1, green: 2 }[color];
    for (const s of this.sets) s.forEach((m, i) => { m.emissiveIntensity = i === idx ? 3.2 : 0.04; });
  }
}
