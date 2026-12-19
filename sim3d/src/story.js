// What the audience reads, kept to a minimum (broadcast style):
//  - a small scorebug per view: which signal, its state, a countdown, and the one number that matters;
//  - a lower third that appears for a few seconds when the signal decides something, one at a time;
//  - a title card when a scenario starts.

export const NAMES = {
  fixed: "Today's signal", actuated: "Push-button signal", extend_only: "Extra-time-only signal",
  adaptive_A: "AI signal A", adaptive_B: "AI signal B", stub_fixed: "Today's signal",
};

// One plain sentence per signal, for the scenario card and the menu.
export const ABOUT = {
  fixed: "Same timing every cycle, whether anyone is there or not.",
  stub_fixed: "Same timing every cycle, whether anyone is there or not.",
  actuated: "Only gives a walk when someone presses the button.",
  extend_only: "A camera adds time for slow walkers, but never gives any back.",
  adaptive_A: "Our design. Adds time for slow walkers, lets small groups cross together, and ends the walk early once everyone is across. Always runs the full countdown, so it works under today's rules.",
  adaptive_B: "Like A, but it can also cut the flashing countdown short once the crossing is empty. Faster for cars, but needs a rule change.",
};

// [title, one sentence, what to watch]
export const SCENARIOS = {
  quiet_night: ["Late night", "A few people, a few cars.", "Does the light stop cars when nobody is crossing?"],
  commute_peak: ["Rush hour", "Lots of people, lots of cars.", "How fast each signal gets everyone moving."],
  senior_zone_12m: ["Senior zone, 12 m", "A short crossing near a senior centre.", "Slow walkers getting the time they need."],
  senior_zone_30m: ["Senior zone, 30 m", "A long crossing near a senior centre.", "Who is still in the road when cars get green."],
  school_release: ["School lets out", "A rush of children at once.", "Whether everyone is across before cars go."],
  strip_tourists: ["Tourist strip", "Groups, and people on their phones.", "Groups crossing together."],
  bad_sensing: ["Camera trouble", "The camera misses people, then drops out at 30:00.", "The signal going back to normal timing when it can't see."],
  event_egress: ["Concert lets out", "A big crowd at 20:00.", "How each signal handles the crowd."],
  emergency_vehicle: ["Ambulance", "An ambulance passes at 15:00 and 45:00.", "The walk held so it can get through."],
};
const RECORDED = ["Recorded crossing", "Real people, filmed by drone, replayed through the signal.", "Real walking speeds."];

export function scenarioText(meta) {
  if (SCENARIOS[meta.scenario]) return SCENARIOS[meta.scenario];
  return /shadow|sind|^\d/.test(meta.scenario || "") ? RECORDED : [String(meta.scenario || "").replace(/_/g, " "), "", ""];
}

const STATE = {
  VEH_GREEN: ["Cars go", "dont"], VEH_YELLOW: ["Changing", "dont"], ALL_RED: ["Changing", "dont"],
  WALK: ["Walk", "walk"], CLEARANCE: ["Finish crossing", "flash"], BUFFER: ["Changing", "dont"],
};
const ICON = {
  walk: '<svg viewBox="0 0 16 16"><circle cx="8.6" cy="2.4" r="1.6"/><path d="M8 4.6 6.4 9.2 4.4 14M6.4 9.2l3 1.6.9 3.8M7.6 5.4 4.9 7.6M8.2 5.4l2.9 2" fill="none" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  dont: '<svg viewBox="0 0 16 16"><path d="M5 14V7.2a1 1 0 0 1 2 0V3a1 1 0 0 1 2 0v4-5a1 1 0 0 1 2 0v5.4-3.6a1 1 0 0 1 2 0V10c0 2.4-1.6 4-4 4z"/></svg>',
};
ICON.flash = ICON.dont;

// Lower thirds: [tag, text, class, priority]. A note only replaces a higher-priority one after it has had its time.
const PRI = { bad: 3, ext: 2, warn: 2, good: 1, dim: 1 };
const HOLD_S = 5;

export class StoryPanel {
  constructor(parent, meta) {
    this.meta = meta;
    this.el = document.createElement("div");
    this.el.className = "view";
    this.el.innerHTML = `
      <div class="bug">
        <div class="bug-who"></div>
        <div class="bug-main"><i class="glyph"></i><span class="state"></span><span class="clock"></span></div>
        <div class="bug-line"><i></i></div>
        <div class="bug-foot"><span>Left in the road at red</span><b>0</b></div>
      </div>
      <div class="lt"><span class="lt-tag"></span><span class="lt-text"></span><button class="hide-text" type="button">Hide</button></div>`;
    this.q = (s) => this.el.querySelector(s);
    this.q(".bug-who").textContent = NAMES[meta.controller] || meta.controller;
    this.el.classList.toggle("ours", /adaptive/.test(meta.controller));
    parent.appendChild(this.el);
    this.reset();
  }

  reset() {
    this.note = null;
    this.stranded = 0;
    this.phase = null;
    this.phaseLen = 1;
    this.said = new Set();
    this.q(".lt").classList.remove("on");
    this._shown = {};
  }

  dispose() { this.el.remove(); }

  _say(tag, text, cls, key = null) {
    const n = this.note;
    if (n && n.age < HOLD_S * 0.5 && PRI[cls] < PRI[n.cls] && n.key !== key) return;
    this.note = { tag, text, cls, key, age: 0 };
    const lt = this.q(".lt");
    this.q(".lt-tag").textContent = tag;
    this.q(".lt-text").textContent = text;
    lt.className = `lt on ${cls}`;
  }

  // tick: the current tick; ticks: every tick passed since the last frame (for their events).
  update(tick, ticks, dtReal) {
    if (!tick) return;
    const ph = tick.phase;
    if (ph !== this.phase) {
      if (this.phase !== null && ph === "WALK" && this.meta.controller === "fixed"
          && !tick.peds.some((p) => p.zone.startsWith("waiting"))) {
        this._say("Wasted", "Walk on schedule. Nobody is waiting.", "dim");
      }
      this.phase = ph;
      this.phaseLen = Math.max(tick.time_left_s, 0.1);
      this.said.clear();
    }
    for (const k of ticks) for (const e of k.events || []) this._event(e, k);

    const [word, icon] = STATE[ph] || [ph, "dont"];
    const hold = ph === "VEH_GREEN" && (tick.time_left_s > 900 || tick.time_left_s <= 0.05);
    const left = Math.max(0, tick.time_left_s);
    const clock = hold ? "" : String(Math.ceil(left));
    const s = this._shown;
    if (s.word !== word) { this.q(".state").textContent = word; s.word = word; }
    if (s.icon !== icon) { this.q(".glyph").innerHTML = ICON[icon]; this.q(".bug").dataset.s = icon; s.icon = icon; }
    if (s.clock !== clock) { this.q(".clock").textContent = clock; s.clock = clock; }
    this.q(".bug-line i").style.transform = `scaleX(${hold ? 1 : Math.min(1, left / this.phaseLen).toFixed(3)})`;
    if (s.stranded !== this.stranded) {
      this.q(".bug-foot b").textContent = this.stranded;
      this.q(".bug-foot").classList.toggle("bad", this.stranded > 0);
      s.stranded = this.stranded;
    }

    if (this.note) {
      this.note.age += dtReal;
      if (this.note.age > HOLD_S) { this.q(".lt").classList.remove("on"); this.note = null; }
    }
  }

  _event(e, tick) {
    const once = (k) => { if (this.said.has(k)) return false; this.said.add(k); return true; };
    switch (e.kind) {
      case "extension": {
        const m = /ped (\d+) needs ([\d.]+) s, ([\d.]+) s left/.exec(e.reason);
        if (!m) return;
        const p = tick.peds.find((q) => q.id === +m[1]);
        const who = p && p.speed_mps > 0.05 ? `Walking ${p.speed_mps.toFixed(1)} m/s` : "A slow walker";
        this._say("Extra time", `${who} needs ${Math.round(+m[2])} s, has ${Math.round(+m[3])} s. The light waits.`, "ext", `ext${m[1]}`);
        break;
      }
      case "cap_reached":
        if (once("cap")) this._say("Limit reached", "Extra time is maxed out. This crossing needs a physical fix.", "warn");
        break;
      case "early_return":
        this._say("Time back", `Crossing is empty. Walk ends ${Math.round(e.value_s ?? 0)} s early.`, "good");
        break;
      case "phase_skipped":
        if (once("skip")) this._say("Time back", "Nobody is waiting. Cars keep green.", "good");
        break;
      case "group_served":
        if (once("group")) {
          const r = e.reason || "";
          if (/slow walker/.test(r)) this._say("Their turn", "A slow walker is waiting. Walk comes now.", "good");
          else if (/road empty/.test(r)) this._say("Their turn", "No cars coming. Walk comes now.", "good");
          else if (/group size/.test(r)) this._say("Their turn", "Enough people waiting. They cross together.", "good");
        }
        break;
      case "fallback":
        if (once("fallback")) this._say("Camera unsure", "Back to normal timing until it can see.", "warn");
        break;
      case "preemption":
        if (once("pre")) this._say("Emergency", "Holding green so the ambulance gets through.", "warn");
        break;
      case "stranded":
        this.stranded++;
        this._say("Unsafe", "Someone is still in the road as cars get green.", "bad", "stranded");
        break;
    }
  }
}
