# Aymen — progress

Owns: controllers, simulator, experiments, fix report (Phases 1, 2; reruns in 4).

## 2026-12-13
- **Done:** repo created and restructured to the plan; plan, rules and decisions written.
- **Next:** align with Andre on the plan changes, then Phase 0 together (types, profiles, fixed controller, tests, CI).
- **Blocked:** nothing. Send the SinD application email from UNLV mail today.

## 2026-12-18 · Workstream A Tasks 1–7 on `feat/engine`
- **Done:**
  - Tasks 1–2: five controllers in one rule state machine (`src/crosswalk/controller/`), `get_controller(name)`. A 20 m crossing gives 25.7 / 27.0 / 35.6 s. Safety invariants pass on 1,000 random scenarios (200 per controller); with health 0 the camera controllers equal `fixed` tick for tick.
  - Task 3: simulator (`src/crosswalk/sim/`). A lone 1.0 m/s walker crosses 20 m in 20 s; the same seed gives the same run.
  - Task 4: results CSV and event-log writers; every log validates against the schema.
  - Task 5: `python -m crosswalk.experiments --quick` runs in about 9 s. The full run (9 scenarios × 5 controllers × 30 seeds × 3 profiles + sweeps = 4,210 simulated hours) took 663 s on 18 workers; the KR-only core grid the task names is about a third of that.
  - Task 6: `python -m crosswalk.fix_report`. On the full results senior zone 30 m ranks 2nd (refuge island + protection-zone timing), senior zone 12 m 8th, quiet night 9th. Strip tourists ranks 1st (site review: late entrants and crowding).
  - Task 7: sweeps for `ext_max_s`, `group_size`, `hold_max_s`; event profile; emergency preemption.
  - Integration test unskipped; shadow mode runs with the real controllers on SinD 8_2_1.
  - `pytest`: 83 passed, 1 skipped (camera test, needs the vision extra).
- **Done (later):** camera demo rendered on GPU, vision tests 15 passed.
- **Next:** check the replay logs in the viewer; put the busy-time car cost next to the refuge-island recommendation in the deck.
- **Blocked:** nothing.

## 2026-12-18 · Live 3D simulator on `feat/sim3d`
- **Done:** `python -m crosswalk.live` opens a stylised real-time 3D crossing driven by the real simulator. Live and replay modes, side by side with fixed timing, kerb drop-ins, five cameras, scrub / pause / slow motion / up to 8x, debug view, procedural sound. Tested in the browser: every control, no console errors. Python tests for the live stepper, drop-ins and the WebSocket.
- **Next:** rehearse on the RTX laptop in Chrome full screen; pick the scenario and drop-ins for the talk.
- **Blocked:** nothing.

