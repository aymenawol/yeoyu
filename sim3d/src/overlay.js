// Tracking marks over people, after the camera demo but quieter: corner brackets on everyone at the
// crossing, a speed label and a time bar only on people in the road, colour only when it matters
// (red: won't make it, teal: just got extra time). Cars get no marks. Drawn in HTML over the canvas.
import * as THREE from "three";

const v = new THREE.Vector3();

export class Overlay {
  constructor(layer) {
    this.layer = layer;
    this.pool = [];
    this.used = 0;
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

  // mine: person id -> time (performance.now) they were added by the viewer; they get amber marks.
  draw(worlds, cam, split, show, mine = new Map()) {
    const now = performance.now();
    this.used = 0;
    this.layer.classList.toggle("off", !show);
    if (show) worlds.forEach((w, i) => {
      const W = split ? innerWidth / 2 : innerWidth;
      const vp = { x: i * W, w: W, h: innerHeight };
      for (const f of w.figures.values()) {
        const info = f.info;
        if (!info || info.opacity < 0.2 || info.zone === "done") continue;
        const s = f.scale || 1, p = f.root.position;
        const r = this._rect(cam, vp, p.x, p.z, 0.32 * s, 0.32 * s, (info.kind === "mobility_aid" ? 1.45 : 1.78) * s, p.y);
        if (!r) continue;
        let cls, frac = null, label = "";
        if (info.zone === "crosswalk") {
          cls = info.glow ? "ext" : info.red ? "red" : "ok";
          if (info.need !== null) frac = info.left > 0 ? info.need / info.left : 1;
          // Labels only where they matter: someone in trouble, someone helped, or a slow walker.
          const slow = info.speed > 0.05 && info.speed < 0.95;
          if (info.red || info.glow || slow) label = `${info.speed.toFixed(1)} m/s`;
          if (info.glow) label += " +time";
          if (!info.red && !info.glow && !slow) frac = null;
        } else if (info.zone.startsWith("waiting")) {
          cls = info.glow ? "ext" : "wait";
          if (info.glow) label = "+time";
        } else if (mine.has(f.id)) cls = "you";   // someone the viewer added, still walking up
        else continue;
        const added = mine.get(f.id);
        if (added !== undefined) {
          if (cls === "ok" || cls === "wait") cls = "you";
          if (!label) label = "Added";
          if (now - added < 4000) cls += " fresh";
        }
        this._set(this._tag(), r, cls, label, frac, info.opacity);
      }
    });
    for (let k = this.used; k < this.pool.length; k++) this.pool[k].style.display = "none";
  }
}
