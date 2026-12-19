// Tracking boxes over people and cars, styled like the camera demo: a box per object, its speed on
// top, and for people crossing a bar of time needed against time left. Drawn in HTML over the canvas.
import * as THREE from "three";

const CAR = { len: 4.35, wid: 1.8, h: 1.45 };
const v = new THREE.Vector3();

export class Overlay {
  constructor(layer) {
    this.layer = layer;
    this.pool = [];
    this.used = 0;
    this.svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    this.svg.id = "zone";
    layer.appendChild(this.svg);
    this.polys = [0, 1].map(() => {
      const p = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
      this.svg.appendChild(p);
      return p;
    });
  }

  // Projects a box (centre x/z on the ground, half sizes, height) into a viewport; null if not visible.
  _rect(cam, vp, cx, cz, hx, hz, h, y0 = 0) {
    let x0 = Infinity, y0p = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const dx of [-hx, hx]) for (const dz of [-hz, hz]) for (const y of [y0, y0 + h]) {
      v.set(cx + dx, y, cz + dz).project(cam);
      if (v.z > 1 || v.z < -1) return null;
      const px = vp.x + (v.x + 1) / 2 * vp.w, py = (1 - v.y) / 2 * vp.h;
      x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0p = Math.min(y0p, py); y1 = Math.max(y1, py);
    }
    if (x1 < vp.x || x0 > vp.x + vp.w || y1 < 0 || y0p > vp.h) return null;
    if (x1 - x0 > vp.w * 0.34 || x0 < vp.x - 4 || x1 > vp.x + vp.w + 4) return null;   // too close, or crosses into the other view
    return { x: x0, y: y0p, w: x1 - x0, h: y1 - y0p };
  }

  _tag() {
    let el = this.pool[this.used];
    if (!el) {
      el = document.createElement("div");
      el.className = "tag";
      el.innerHTML = "<span></span><b><i></i></b>";
      el._lbl = el.firstChild;
      el._bar = el.lastChild;
      el._fill = el._bar.firstChild;
      el._state = {};
      this.layer.appendChild(el);
      this.pool.push(el);
    }
    this.used++;
    el.style.display = "";
    return el;
  }

  _set(el, r, cls, label, frac, opacity) {
    const s = el._state;
    el.style.transform = `translate(${r.x.toFixed(1)}px, ${r.y.toFixed(1)}px)`;
    el.style.width = `${Math.max(6, r.w).toFixed(1)}px`;
    el.style.height = `${Math.max(6, r.h).toFixed(1)}px`;
    if (s.cls !== cls) { el.className = `tag ${cls}`; s.cls = cls; }
    if (s.label !== label) { el._lbl.textContent = label; s.label = label; }
    const showBar = frac !== null;
    if (s.bar !== showBar) { el._bar.style.display = showBar ? "" : "none"; s.bar = showBar; }
    if (showBar) el._fill.style.width = `${Math.round(Math.min(1, frac) * 100)}%`;
    el.style.opacity = opacity.toFixed(2);
  }

  draw(worlds, cam, split, show) {
    this.used = 0;
    this.layer.classList.toggle("off", !show);
    if (show) worlds.forEach((w, i) => {
      const W = split ? innerWidth / 2 : innerWidth;
      const vp = { x: i * W, w: W, h: innerHeight };
      this._zone(i, w, cam, vp);
      for (const f of w.figures.values()) {
        const info = f.info;
        if (!info || info.opacity < 0.2 || info.zone === "done") continue;
        const s = f.scale || 1, p = f.root.position;
        const r = this._rect(cam, vp, p.x, p.z, 0.32 * s, 0.32 * s, (info.kind === "mobility_aid" ? 1.45 : 1.78) * s, p.y);
        if (!r) continue;
        let cls = "ped", frac = null;
        if (info.zone === "crosswalk") {
          cls = info.glow ? "ped ext" : info.red ? "ped red" : "ped ok";
          if (info.need !== null) frac = info.left > 0 ? info.need / info.left : 1;
        } else if (info.zone.startsWith("waiting")) cls = info.glow ? "ped ext" : "ped wait";
        const label = info.speed > 0.05 ? `${info.speed.toFixed(1)} m/s` : "";
        this._set(this._tag(), r, cls, label, frac, info.opacity);
      }
      for (const car of w.cars.values()) {
        const p = car.root.position;
        if (p.x < -75 || p.x > 45) continue;
        const r = this._rect(cam, vp, p.x, p.z, CAR.len / 2, CAR.wid / 2, CAR.h);
        if (!r || r.w < 10) continue;
        const kmh = car.v * 3.6;
        this._set(this._tag(), r, "car", kmh < 2 ? "stopped" : `${Math.round(kmh)} km/h`, null, 1);
      }
    });
    for (let k = this.used; k < this.pool.length; k++) this.pool[k].style.display = "none";
    if (!show || worlds.length < 2) this.polys[1].setAttribute("points", "");
    if (!show) this.polys[0].setAttribute("points", "");
  }

  // The crosswalk outline, like the cyan box in the camera demo.
  _zone(i, w, cam, vp) {
    const L = w.L, pts = [];
    for (const [x, z] of [[-2, -L / 2], [2, -L / 2], [2, L / 2], [-2, L / 2]]) {
      v.set(x, 0.02, z).project(cam);
      if (v.z > 1 || v.z < -1) { this.polys[i].setAttribute("points", ""); return; }
      pts.push(`${(vp.x + (v.x + 1) / 2 * vp.w).toFixed(1)},${((1 - v.y) / 2 * vp.h).toFixed(1)}`);
    }
    this.polys[i].setAttribute("points", pts.join(" "));
  }
}
