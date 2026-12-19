// Plain-English text for the audience: what the scenario is, which stage the light is in, and a
// caption each time the signal makes a decision. One StoryPanel per view.

export const NAMES = {
  fixed: "Today's signal", actuated: "Push-button signal", extend_only: "Extra-time-only signal",
  adaptive_A: "Our AI signal", adaptive_B: "Our AI signal (B)", stub_fixed: "Today's signal",
};
export const SUBS = {
  fixed: "Fixed timer: same walk time every cycle, whoever is there",
  actuated: "Walk only when the button is pressed",
  extend_only: "Adds time for slow walkers, never gives time back",
  adaptive_A: "Adds time when someone needs it, gives it back when nobody does",
  adaptive_B: "Adds time when someone needs it, gives it back when nobody does",
  stub_fixed: "Fixed timer: same walk time every cycle",
};

export const SCENARIOS = {
  quiet_night: ["Late at night", "Only a few people come by.",
    "The fixed timer still stops cars for an empty crossing. Ours keeps cars moving until someone is actually waiting."],
  commute_peak: ["Rush hour", "Lots of cars and lots of people.",
    "How long people wait, and how fast the cars get moving again."],
  senior_zone_12m: ["Senior zone, short crossing", "A 12 m crossing near a senior centre. Many older people, some with walkers or wheelchairs.",
    "Slow walkers getting extra time when they need it."],
  senior_zone_30m: ["Senior zone, long crossing", "A 30 m crossing near a senior centre. Slow walkers often can't finish before cars get green.",
    "Red boxes are people who won't make it. Teal boxes are people the AI signal just gave extra time."],
  school_release: ["School lets out", "A rush of children crossing at once.",
    "Whether everyone gets across before cars go."],
  strip_tourists: ["Busy tourist strip", "Groups walking together and people looking at their phones.",
    "Groups being served together, and slow groups getting extra time."],
  bad_sensing: ["Camera trouble", "The camera misses some people and goes offline for 5 minutes (from 30:00).",
    "When the camera can't see well, the AI signal falls back to normal timing so nobody is put at risk."],
  event_egress: ["Concert lets out", "A huge crowd leaves all at once (from 20:00).",
    "How each signal copes with a crowd."],
  emergency_vehicle: ["Emergency vehicle", "An ambulance comes through at 15:00 and 45:00.",
    "The AI signal holds the walk so the ambulance can pass, then serves people."],
};
const RECORDED = ["Real people, recorded", "People filmed by drone at a real intersection, replayed through the signal.",
  "Real walking speeds, and what the signal would have done for them."];

export function scenarioText(meta) {
  if (SCENARIOS[meta.scenario]) return SCENARIOS[meta.scenario];
  return /shadow|sind|^\d/.test(meta.scenario || "") ? RECORDED : [String(meta.scenario || "").replace(/_/g, " "), "", ""];
}

const STAGES = {
  VEH_GREEN: ["Cars go", "People wait for their turn", 0],
  VEH_YELLOW: ["Changing", "Cars' light turning red", 3],
  ALL_RED: ["Changing", "Everything red for a moment, so the road is clear", 3],
  WALK: ["Walk", "People can start crossing", 1],
  CLEARANCE: ["Finish crossing", "Don't start now. People already crossing must finish", 2],
  BUFFER: ["Changing", "Last people reach the kerb before cars go", 3],
};
const PILLS = ["Cars go", "Walk", "Finish crossing", "Changing"];

const fmt = (s) => (s < 10 ? s.toFixed(1) : Math.round(s).toString());

export class StoryPanel {
  constructor(parent, meta) {
    this.meta = meta;
    this.el = document.createElement("div");
    this.el.className = "story";
    const name = NAMES[meta.controller] || meta.controller;
    this.el.innerHTML = `
      <div class="who"><b></b><span></span></div>
      <div class="stage"><div class="big"></div><div class="left"></div></div>
      <div class="desc"></div>
      <div class="pills">${PILLS.map((p) => `<i>${p}</i>`).join("")}</div>
      <div class="bar"><i></i></div>
      <div class="counts"></div>
      <div class="totals"></div>
      <div class="notes"></div>`;
    this.el.querySelector(".who b").textContent = name;
    this.el.querySelector(".who span").textContent = SUBS[meta.controller] || "";
    this.el.classList.toggle("ours", /adaptive/.test(meta.controller));
    parent.appendChild(this.el);
    this.q = (s) => this.el.querySelector(s);
    this.pills = [...this.el.querySelectorAll(".pills i")];
    this.reset();
  }

  reset() {
    this.notes = [];
    this.stats = { stranded: 0, ext: 0, back: 0, skipped: 0 };
    this.phase = null;
    this.phaseLen = 1;
    this.said = new Set();
    this.q(".notes").innerHTML = "";
  }

  dispose() { this.el.remove(); }

  _note(text, cls = "", key = null) {
    if (key) {
      const old = this.notes.find((n) => n.key === key);
      if (old) { old.text = text; old.age = 0; old.cls = cls; this._render = true; return; }
    }
    this.notes.unshift({ text, cls, key, age: 0 });
    this.notes.length = Math.min(this.notes.length, 3);
    this._render = true;
  }

  // tick: the current tick; ticks: every tick passed since the last frame (for their events).
  update(tick, ticks, dtReal) {
    if (!tick) return;
    const ph = tick.phase;
    if (ph !== this.phase) {
      if (this.phase !== null && ph === "WALK" && this.meta.controller === "fixed") {
        const waiting = tick.peds.filter((p) => p.zone.startsWith("waiting")).length;
        if (!waiting) this._note("Walk starts on schedule, even though nobody is waiting. Cars stop for nothing.", "dim");
      }
      this.phase = ph;
      this.phaseLen = Math.max(tick.time_left_s, 0.1);
      this.said.clear();
    }
    for (const k of ticks) for (const e of k.events || []) this._event(e, k);

    const st = STAGES[ph] || [ph, "", 3];
    this.q(".big").textContent = st[0];
    this.q(".big").dataset.s = ph;
    const hold = ph === "VEH_GREEN" && (tick.time_left_s > 900 || tick.time_left_s <= 0.05);
    const left = hold ? null : tick.time_left_s;
    this.q(".left").textContent = hold ? "until someone waits" : `${fmt(Math.max(0, left))} s left`;
    this.q(".desc").textContent = st[1];
    this.pills.forEach((p, i) => p.classList.toggle("on", i === st[2]));
    this.q(".bar i").style.width = left === null ? "0%" : `${Math.max(0, Math.min(1, left / this.phaseLen)) * 100}%`;

    const waiting = tick.peds.filter((p) => p.zone.startsWith("waiting")).length;
    const crossing = tick.peds.filter((p) => p.zone === "crosswalk").length;
    this.q(".counts").innerHTML =
      `<span><b>${waiting}</b> waiting</span><span><b>${crossing}</b> crossing</span><span><b>${tick.veh_queue ?? 0}</b> cars queued</span>`;
    const s = this.stats;
    this.q(".totals").innerHTML =
      `<span class="${s.stranded ? "bad" : ""}"><b>${s.stranded}</b> left in the road at red</span>` +
      (/adaptive|extend/.test(this.meta.controller) ? `<span class="good"><b>${Math.round(s.ext)} s</b> extra time given</span>` : "") +
      (/adaptive|actuated/.test(this.meta.controller) ? `<span class="good"><b>${Math.round(s.back)} s</b> given back to cars</span>` : "");

    for (const n of this.notes) n.age += dtReal;
    const before = this.notes.length;
    this.notes = this.notes.filter((n) => n.age < 9);
    if (this._render || before !== this.notes.length) {
      this._render = false;
      const box = this.q(".notes");
      box.innerHTML = "";
      for (const n of this.notes) {
        const d = document.createElement("div");
        d.className = `note ${n.cls}`;
        d.textContent = n.text;
        box.appendChild(d);
      }
    }
    for (const [i, d] of [...this.q(".notes").children].entries()) {
      const n = this.notes[i];
      if (n) d.style.opacity = Math.min(1, (9 - n.age) / 2).toFixed(2);
    }
  }

  _event(e, tick) {
    const once = (k) => { if (this.said.has(k)) return false; this.said.add(k); return true; };
    switch (e.kind) {
      case "extension": {
        const m = /ped (\d+) needs ([\d.]+) s, ([\d.]+) s left/.exec(e.reason);
        const add = e.value_s ?? 0;
        this.stats.ext += add;
        if (!m) return;
        const p = tick.peds.find((q) => q.id === +m[1]);
        const sp = p && p.speed_mps > 0.05 ? ` walking ${p.speed_mps.toFixed(1)} m/s` : "";
        this._note(`Someone${sp} needs ${(+m[2]).toFixed(0)} s but only has ${(+m[3]).toFixed(0)} s. The light adds time.`, "ext", `ext${m[1]}`);
        break;
      }
      case "cap_reached":
        if (once("cap")) this._note(`Extra-time limit reached (${Math.round(e.value_s ?? 0)} s). This crossing may need a physical fix, like a median island.`, "warn");
        break;
      case "early_return":
        this.stats.back += e.value_s ?? 0;
        this._note(`Crosswalk is empty, so the walk ends ${fmt(e.value_s ?? 0)} s early and cars go sooner.`, "good");
        break;
      case "phase_skipped":
        this.stats.skipped++;
        if (once("skip")) this._note("Nobody is waiting, so cars keep their green.", "good");
        break;
      case "group_served":
        if (once("group")) {
          const r = e.reason || "";
          this._note(/slow walker/.test(r) ? "A slow walker is waiting, so their turn comes right away."
            : /road empty/.test(r) ? "No cars coming, so people get to cross right away."
            : /group size/.test(r) ? "Enough people are waiting, so they cross together in one go."
            : "People have waited long enough. Their turn now.", "");
        }
        break;
      case "fallback":
        if (once("fallback")) this._note("The camera can't see well right now, so the light runs normal fixed timing to be safe.", "warn");
        break;
      case "preemption":
        if (once("pre")) this._note("Emergency vehicle coming: cars keep green so it can get through.", "warn");
        break;
      case "stranded":
        this.stats.stranded++;
        this._note("Someone was still in the road when cars got green.", "bad", `str${Math.floor(tick.t)}`);
        break;
    }
  }
}
