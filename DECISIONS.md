# Decisions

Append only. Each entry: date, who, decision, reason.

## 2026-12-13 · Aymen
- **Plan.** Build Andre's December 12 plan with the changes listed at the top of `docs/plan.md`.
- **Ownership.** Aymen owns controllers, simulator, experiments and the fix report; Andre owns public data, shadow mode, vision and the viewer. Reason: controllers and simulator come first, and Aymen is free sooner.
- **Fix report back in scope (Must).** It was in the team's original idea and costs little on top of the simulator.
- **Event profile and emergency preemption are Stretch.** Reason: 17 days left, exams.
- **Variant A is the product; Variant B is future work.** Reason: cutting clearance short is outside current US and Korean practice.
- **Footage.** Free public clips for the camera demo (first choice Mixkit "Busy intersection aerial view"); optional Daejeon and UNLV clips, demo only.
- **Results are git-ignored until the Dec 30 freeze.** Reason: avoid merge conflicts from regenerated files.
- **Datasets.** SinD application to be sent by Aymen from a UNLV address; Waterloo licence to be confirmed by email; Purdue is CC0.

## 2026-12-18 · Andre
- **Contract committed to `main`** (`04d8272`) before either branch starts, as `docs/contract.md` says. The contract files stay frozen until the merge.
- **Python 3.11+** (`requires-python = ">=3.11"`), as the plan says. Current numpy and pandas releases also need 3.11 or later. WSL Ubuntu ships 3.10 without venv, so the dev setup uses uv: `uv venv -p 3.11 .venv`, then `uv pip install -e ".[dev]"`.
- **Dependencies.** `ultralytics==8.4.247` (latest on PyPI on Dec 18) and `opencv-python` go in an optional `vision` extra. That way the engine branch doesn't install torch. `jsonschema` is a core dependency, used to validate event logs. `pytest` and `hypothesis` go in a `dev` extra. The other libraries have lower bounds only.
- **Profiles.** Values come from the plan's Parameters table. `speed_floor_mps: 0.3` and `ext_margin_s: 2` come from signal rule 3. All three profiles use the same controller parameters. Yellow, all-red and buffer times are not included because the plan gives no values. **Open for Aymen:** pick them with a source; adding them is a contract change.
- **Event-log schema is strict** (`additionalProperties: false`), to catch misspelled fields before the merge. `controller` and `scenario` are free strings, so shadow logs from the stub controller validate. `profile` is limited to the three profile names. `value_s` is optional on events.
- **Fixtures are made-up data.** Scenario names start with `fixture_` so they can't be mistaken for results. The sample log uses KR timing on a 10 m crossing, so two cycles fit in 60 s. It uses yellow 3 s, all-red 1 s and buffer 1 s, and a planned 10 s WALK so the early return has time to give back. These values exist only in the fixture. The sample results are all KR with seeds 1 and 2, so the timing-profile chart has one profile to show.
- **Open for Aymen: early return.** The base time is `walk_min_s + length / design_speed`. If WALK equals `walk_min_s` and the rest is clearance, a WALK-only early return (Variant A) never saves time. We need to decide how WALK and clearance split the base time.
- **`report.py` owner is Andre**, following `docs/workstream-a.md` and `docs/workstream-b.md`. `docs/plan.md` lists it as Shared.

## 2026-12-18 · Andre (Workstream B, Tasks 1–5)
- **Viewer embeds the schema.** `viewer/index.html` carries a copy of `schemas/event_log.schema.json` and its own small validator, so it works from `file://` with no network. A test fails if the copy drifts from the contract file.
- **Sweep rows in the results CSV are named `<scenario>@<param>=<value>`** (for example `fixture_mixed@ext_max_s=8`). `report.py` draws a sensitivity chart per swept parameter from these rows and leaves them out of the headline. **Open for Aymen:** use this naming in `experiments.py`, or tell me the one you prefer.
- **Profile chart shows the mean of per-scenario means, with no CI.** Pooling runs across scenarios gives an interval that mixes scenario differences with run noise, which reads as false precision.
- **SinD: the public v1.0 sample only** (Tianjin recording 8_2_1, from the SinD GitHub repository), not the full dataset, which needs the application. Licence: modified CC0, no commercial use; the contest entry is non-commercial. Cite Xu et al., ITSC 2022. Files stay in `data/raw/` and are not committed.
- **SinD pedestrian phase is a proxy.** The sample has no pedestrian signals. WALK is taken as the green of the vehicle light parallel to the crosswalk, and CLEARANCE as its yellow. The light-to-approach mapping (lights 1, 4, 5, 8 north–south; 2, 3, 6, 7 east–west) comes from the dataset figure. The data agrees: on the west crosswalk, 9 crossings start on light 1 green against 4 on light 2.
- **SinD map projection.** The Lanelet2 map stores small lat/lon values. They are converted to metres with fixed factors (111,319.49 m per degree of longitude, 110,574.28 m per degree of latitude). The crosswalk outlines line up with the tracks in the overlay plot.
- **SinD filters and zones** (in `config/sites/sind_tianjin.yaml`):
  - Pedestrian tracks that move less than 1.0 m in total are dropped. P2 stands still for the whole 1,201.6 s recording and would otherwise fill the waiting zone.
  - A crossing starts within 25% of one end of the crosswalk strip and ends within 25% of the other.
  - Speed is along-crosswalk distance over time.
- **Two "stranded" definitions, kept apart.**
  - Crossings table: a crossing during which the parallel light turned from yellow to red.
  - Shadow summary: anyone inside the crosswalk zone when a CLEARANCE phase ends (recorded or shadow).
  - Red entries (13 of 27 crossings in 8_2_1) are counted, not dropped. Tianjin pedestrians do start on red.
- **Purdue and Waterloo not used.** Purdue gives pixel tracks with no calibration. The Waterloo licence for contest use is still unconfirmed.
- **Shadow mode is a counterfactual on recorded people.** People keep their recorded paths, so waits and vehicle delays in shadow logs are the recorded values. Only the signal timeline and the events change. Events come from the controller's `SignalCommand`s:
  - extension: when `extension_used_s` rises
  - early return: when WALK ends with time left
  - fallback: when the reason says so
  - stranded: as defined above
  The 180 s window shown is the one with the most people in the crosswalk.
- **Stub controller** (`tests/stubs/stub_controller.py`) runs a fixed cycle. Its yellow 3 s, all-red 1 s and buffer 1 s are the fixture values, used only until Aymen's controllers land.
- **Vision stack.** YOLO26s (`yolo26s.pt`) with ByteTrack on CPU torch (no GPU on this machine).
  - ByteTrack uses Ultralytics' own assignment (`linear_assignment(..., use_lap=False)`) instead of the `lap` package. Adding `lap` would change `pyproject.toml`, and Ultralytics would otherwise try to pip-install it at run time.
  - Weights live in `data/raw/models/`.
- **Demo clip: Pexels 30935166, not Mixkit "Busy intersection".** In the Mixkit clip people are about 8–10 px tall. Two tries found no people: full-frame detection, then 3× crops of the intersection on 12 frames. The Pexels clip (2560×1440, 17.5 s, Pexels licence, no attribution required) shows a wide zebra crossing with many people. Every frame credits it by its Pexels ID. The creator's name is unchecked: the Pexels page shows a bot check to scripts. **To do (Andre):** open the page by hand and add the name to the site file before the clip is shown in public.
- **Demo calibration is assumed, not surveyed.**
  - Scale: the stripe pitch measures 46.8 px. It is taken as the 1.0 m pitch of a GB 5768.3 zebra (0.40 m stripe + 0.60 m gap), which gives 33.4 m × 17.0 m. Cross-check: a parked sedan in frame 192 is 238 px long, which gives 48.6 px/m if it is 4.9 m long (4% off).
  - The drone pans, so every frame is registered to frame 192 before the homography is applied. Each frame is matched straight to frame 192 with ORB features, a 0.75 ratio test and a RANSAC similarity fit. A frame with fewer than 40 inlier matches is chained through its neighbour; that applies to 24 of 419 frames, all near the end. The first version chained every frame to the one before. It drifted about 330 px by the last frame because the repeating stripes gave wrong matches.
- **Demo signal timing is illustrative.** The clip has no signal data. The KR base time for 33.4 m (7 s + 33.4 s = 40.4 s) is set to end when the clip ends. The video says "ILLUSTRATIVE" on every frame. No statistic comes from the clip; it only shows the pipeline. Frames per second go to `results/vision_fps.csv`.
- **Riders are not judged in the demo.** YOLO boxes a cyclist as a person. Anyone on the crosswalk moving faster than 3.0 m/s (`max_walk_mps` in the site file) gets a grey box and no verdict. That was 8 of 84 crosswalk tracks.
- **Speed smoothing fix.** The 0.5 s median shrinks at a track's ends, which made speed there about 12% low. Speed now comes only from full median windows, and the ends take the nearest full value.
- **Known viewer limitation.** A far-side starter's walking direction is inferred from a `waiting_far` tick. A person with no `waiting_far` tick is drawn as starting from the near side.
- **README Commands** now lists the Workstream B commands. The README is shared, so Aymen sees this in the pull request.

## 2026-12-18 · Aymen
- **Yellow 4 s, all-red 2 s, buffer 3 s in all three profiles** (contract change to `config/profiles.yaml`). Basis: MUTCD requires a buffer of at least 3 s after pedestrian clearance; yellow and all-red are typical values (ITE yellow 3 to 6 s by approach speed, all-red 1 to 2 s; Korean signals commonly use 3 s yellow). Same values in every profile so timing differences come only from the walking-speed rules. Exact sources to be linked in `results/numbers.md` before the deck.
- **WALK stays at `walk_min_s`; no invented slack.** Answers Andre's early-return question: with WALK at its minimum, a WALK-only early return rarely saves time. Variant A's savings come from skipping the pedestrian phase when nobody waits and from group hold; Variant B (ending clearance early) shows what a rule change would add. Report it that way rather than lengthening WALK to make early return look useful.
- **Sweep rows use `<scenario>@<param>=<value>`**, as Andre proposed and `report.py` already reads.
- **Merge order changed.** Workstream B merged into `main` on Dec 18 (PR #1) because it was finished and touches no contract file. `feat/engine` branches from that `main`; after it merges, a follow-up swaps the stub controller for `get_controller(name)` and unskips the integration test.
- **Scenarios.** Task 5 runs seven core scenarios, with senior zone at both 12 m and 30 m so the fix report can tie a recommendation to crossing length. Event egress and emergency vehicle move to Task 7 with the features they need.

## 2026-12-18 · Aymen (Workstream A, Tasks 1–7)
- **One state machine, five configurations.** `controller/base.py` holds the rules; `fixed`, `actuated`, `extend_only`, `adaptive_A`, `adaptive_B` switch them on and off. Shared code means the baselines and the product differ only in the rules being compared.
- **Fixed baseline green is 30 s** (`fixed_veh_green_s`, assumption). Cycle for 20 m KR: 30 + 4 + 2 + 7 + 20 + 3 = 66 s.
- **Engine defaults added to `config/profiles.yaml`** (owner's call, contract change): `fixed_veh_green_s: 30`, `fallback_health: 0.5`, `recover_health: 0.7`, `empty_hold_s: 2`. All assumptions.
- **Baselines have no vehicle detection.** `actuated` and `extend_only` serve a call as soon as `veh_min_green_s` (15 s) has run, as the plan describes. Real actuated signals usually also hold green while vehicles keep arriving (gap-out, max-out), so at 1,000 veh/h these baselines are harsher on drivers than a real actuated signal. **Open:** add vehicle gap-out to all non-fixed controllers if the vehicle-delay comparison goes on a slide.
- **Button and fixed controllers see ground truth; camera controllers see the noisy camera view.** A push button doesn't miss people; a camera does.
- **Camera call is latched** once anyone is seen waiting, so a missed detection can't cancel a call.
- **Extensions are granted in whole seconds** and never taken back, so the countdown only ever grows. Cap reached means someone still needed time after `ext_max_s` was spent; that is what `cycles_cap_hit` counts.
- **Early return needs the crossing to look empty for `empty_hold_s` (2 s)**, so one missed detection can't end WALK or clearance.
- **Fallback** starts below detection health 0.5 and ends at 0.7 or above. In fallback, phases run on fixed timing from wherever the cycle is; a phase already extended is not cut. With health 0 from the start, output equals `fixed` tick for tick (tested on all three profiles).
- **Emergency preemption (all controllers):** vehicle green holds while the flag is set; WALK finishes its minimum, clearance and buffer run in full, and a pedestrian phase that hasn't started is skipped. A held phase never shortens the next one.
- **Event profile (adaptive only):** `config/events.yaml`, event egress 20:00–40:00 min: `walk_min_s` 12, `ext_max_s` 10, `hold_max_s` 20. Safety minimums are never lowered.
- **Pedestrian model** (`sim/pedestrians.py`, all assumptions): speeds adult 1.30±0.20, older 1.00±0.15 (15th percentile 0.85, as the plan), mobility aid 0.75±0.10, child 1.10±0.20, tourist group 1.10±0.15 at its slowest member's pace, distracted 1.10±0.25 m/s, clipped to 0.4–2.0. Reaction 1.0–3.0 s by type. Late entry during the flashing clearance: adult 10%, older 3%, mobility aid 0%, child 10%, group 25%, distracted 35%, and only while the countdown shows at least half the time the person needs. No one starts on solid red.
- **Vehicles:** two lanes, 2 s start-up delay and 2 s saturation headway (textbook placeholders). A vehicle arriving on green to an empty lane passes without delay.
- **Sensing:** per tick miss probability, position error per tick, speed error as one steady bias per person (a smoothed tracker's error, not fresh noise every tick). Default miss 2%, position 0.2 m, speed 0.08 m/s. Bad sensing: 20% miss and a 5-minute outage (health 0) at 30:00.
- **Scenarios:** senior zone runs at 12 m and 30 m; bad sensing is the senior mix at 20 m. Quick mode runs quiet night and both senior zones so the fix report check can run on it.
- **returned_green_s** = time cut by early returns + vehicle green held beyond the fixed plan's 30 s because no one asked to cross. Zero for `fixed`.
- **Fix report:** product controller `adaptive_A`, KR profile. Flag above 20% cap-hit rate (plan default). Long crossing means above 25 m (the 20 m default is not "long"); slow-walker share threshold 30%.
- **Replay logs:** seed 1, KR, one 180 s window per scenario shared by all five controllers, chosen where the fixed and adaptive_A runs have the most weighted events (stranded first).
- **Integration test unskipped** on this branch, since Workstream B is already in `main`. It writes quick results into `results/`.

## 2026-12-18 · Aymen (vehicle detection)
- **All non-fixed controllers now have vehicle detection.** Once someone waits and minimum green is served, green continues while vehicles are queued (gap-out when the queue empties) up to `veh_max_green_s` = 40 s (assumption, added to `config/profiles.yaml`), and never so long that a pedestrian waits past `ped_max_wait_s`. `adaptive_A/B` keep group hold, which can end green sooner for a group of `group_size`, a wait of `hold_max_s` or a slow walker. Replaces the "baselines have no vehicle detection" entry above.
- **Pedestrian wait is now kerb arrival until WALK shows** (or until stepping off, for a late entrant). The person's own reaction time is no longer counted; it is not the signal's delay.
- **Finding from the rerun:** with fair baselines, `adaptive_A` keeps its stranded-rate lead (commute peak 0.6% vs fixed 2.1%) but has higher vehicle delay than `extend_only` in heavy traffic (commute peak 44.5 s vs 19.0 s), because group hold ends green for a group of 4 while cars are still queued. The `hold_max_s` sweep shows 45 s brings commute-peak delay to 28 s with the same stranded rate. **Open:** retune group hold for heavy traffic before the deck.

## 2026-12-18 · Aymen (group hold retune)
- **Gap-out needs 3 s with no vehicle queued** (`veh_gap_s`, assumption), not one empty tick. Real detectors wait for a gap; ending green the moment the stop line clears ran too many pedestrian phases.
- **Group hold now batches people while traffic flows and never cuts green while vehicles are queued before max green.** At a gap-out or max green, adaptive serves once `group_size` people wait, a slow walker waits, or the longest wait reaches `hold_max_s`. When the road has had no queued vehicle for `veh_quiet_s` (10 s), a lone walker is served at once. Replaces the earlier group-hold rule, which ended green for a group of 4 while cars were still queued.
- **Tuned defaults** (10-seed comparisons on commute peak, strip tourists, senior zone 30 m, quiet night, school release): `group_size` 6 (was 4), `hold_max_s` 45 (was 30), `veh_min_green_s` 25 (was 15), `veh_max_green_s` 50 (was 40). Sweeps now cover group size 2–10 and hold 15–75 s.
- **Result (full run, KR, 30 seeds), adaptive_A against today's fixed signals:**
  - Stranded rate is 60–95% lower in every scenario.
  - Mean pedestrian wait is lower in every scenario.
  - Car delay is lower off-peak (quiet night 4.0 vs 11.1 s, school release 11.8 vs 13.1 s) and 0.9–2.1 s higher at busy times (commute peak 16.7 vs 15.8 s, strip 18.0 vs 15.8 s, senior zone 30 m 20.2 vs 18.3 s).
  - The busy-time cost is mostly the safety extensions themselves: in the 30 m senior zone both run 48 pedestrian phases an hour, and fixed strands 11.1% of people against 3.9%.
  - Tuning cannot remove that cost without giving up the extensions. Present it as the price of not stranding people, next to the refuge-island recommendation that removes the need.

## 2026-12-18 · Aymen (camera demo render)
- **Demo rendered on GPU** (RTX 3050, `device: cuda:0` in `config/sites/pexels_30935166.yaml`; set `cpu` on a machine without CUDA). PyTorch 2.11 cu128 installed from the PyTorch index before `pip install -e ".[dev,vision]"`. YOLO26s + ByteTrack: 10.6 frames/s for detection and tracking (CPU was 1.27); frame registration stays on CPU, 1.26 frames/s end to end. 82 tracks on the crosswalk, up to 44 at once.
- **Video codec:** OpenCV writes `mp4v`, which plays in desktop players but not in web browsers. Re-encode to H.264 before embedding the clip in a web page or the deck.
- **Creator credit** still unchecked: Pexels shows a bot check to automated browsers. The licence needs no attribution, so the clip can be shown as "Video: Pexels 30935166".

## 2026-12-18 · Aymen (live 3D simulator)
- **Real-time 3D app, not a video,** so presenters can drive it on stage: `sim3d/` (three.js r187) served by `python -m crosswalk.live`, which runs the unchanged simulator and controllers. The browser owns the clock and asks the server for ticks a little ahead of the playhead over a WebSocket, so pause, slow motion and scrubbing never touch the simulator. Standard library only on the Python side (a minimal RFC 6455 WebSocket), so no new dependency.
- **Live stepper** `crosswalk.sim.live.LiveSim` is the batch runner's loop one tick at a time; a test checks its ticks match `runner.run` for the same seed. `LiveSession` steps several controllers in lockstep on the same seed (common random numbers), so side by side shows the same people under both.
- **Drop-ins:** `World.inject` adds people at a kerb (slow walker 0.6 m/s, wheelchair 0.7 m/s, child, group of 4). In compare mode every controller gets the same person. Existing tests unchanged and passing.
- **Look:** stylised and procedural, inspired by clean explainer-video styling but copying no one's graphics, intros or music. Matte faceless figures on a hand-built joint rig; walk cadence and stride follow each person's simulated speed; children scaled down, older people stooped (some with canes), mobility aids as a rollator or wheelchair; groups dressed alike. Dusk light, mostly grey city, PCF shadows, environment reflections, bloom on lamps and signals, depth of field, ACES filmic tone mapping, a grade with grain and vignette.
- **Colour meaning:** red = this person needs more time than the signal has left (time left includes clearance during WALK); a teal ring = an extension was granted for them. Nothing else is coloured.
- **No on-screen text or numbers** except the controls dock (fades when the mouse is still, `H` hides it) and the hidden `D` debug view for Q&A. Compare-mode side labels sit with the dock and fade with it.
- **Assets and licences:** everything is procedural (geometry, canvas textures, WebAudio sounds), so there are no third-party models, textures or recordings to license. The only third-party code is three.js r187 (MIT, licence kept at `sim3d/vendor/three/LICENSE`), vendored so the demo works offline.
- **Sound:** all from the simulation: city ambience (filtered noise), footsteps on each footfall panned by position, a chirp when WALK starts, a countdown tick each second of clearance, a quiet locator tone while waiting, an engine note when a stopped car pulls away, and a soft bell on an extension. Cues are muted above 2x speed; in compare mode they follow the right-hand view.
- **Performance:** static scenery is merged by material (610 to 186 draw calls). Render cost measured at 6.5 ms per frame on the Intel Iris Xe at 766x690 (the app's browser pane caps at 30 fps and uses the integrated GPU); the RTX 3050 has headroom. Pixel ratio capped at 1.5 and steps down automatically if the frame rate stays under 25.
- **Replay fallback:** replay logs have no kerb side or approach distance, so the client infers the side from the first waiting zone and the approach from the time since the person appeared. Replay extension events glow but the extension total is not in the logs.
- **Known limits:** the emergency vehicle has no siren model (the log has no vehicle type); vehicles are drawn in the approach lanes only, as the simulator models one approach.

## 2026-12-18 · Aymen (3D simulator: boxes and text)

- **Reverses "no on-screen text".** Watching without words did not explain what was happening, so the
  3D view now has camera-demo-style tracking boxes with speeds, a stage panel per view, decision
  captions and a scenario card. `T` hides all of it for a clean shot.
- **Units:** m/s for people (walking-speed standards use it), km/h for cars (easier for an audience).
- **Box colours** match the 3D figures: green will make it, red won't, teal just got extra time,
  dashed white waiting. Boxes are HTML over the canvas, so they stay sharp at any resolution.
- **Totals** in the panel count from the start of the run (or the last scrub), so in side-by-side mode
  the two signals can be compared at a glance.

## 2026-12-19 · Aymen (web version)

- **Same Python in the browser, not a rewrite.** Pyodide runs src/crosswalk/sim and controller unchanged
  in a Web Worker, so the website matches the experiments exactly (same code, same numpy random numbers).
  The message protocol moved to `crosswalk.sim.protocol`, shared by the local server and the worker.
- **Speed:** measured about 600x real time for two controllers side by side at rush hour, so 8x playback
  has headroom. Cost: a first download of about 10 MB (cached afterwards), from the jsdelivr CDN, pinned
  to Pyodide 314.0.8.
- **Loading screen:** a dusk street where the zebra crossing is the progress bar; a faceless walker
  crosses inside a camera-demo tracking box labelled with the download speed, and the walk signal counts
  down the estimated seconds left. If Python can't start, it offers the recorded runs instead.
- **No SinD data online:** the web build copies only simulated replay logs.

## 2026-12-19 · Aymen (quieter on-screen graphics)

- **Too much to read.** The first pass had a full panel per view, stacked captions, a legend and boxes
  on every car. Following broadcast scorebug and game HUD practice (show only what matters now, group
  it in one corner, keep captions on screen 3 to 6 seconds), it is now a scorebug, one lower third at a
  time, and a title card.
- **Less of the generated look:** no frosted-glass panels, glows or chip rows; flat dark plates, square
  corners, one accent colour (teal) that only ever means "extra time", red that only means "won't make
  it".
- **Marks follow relevance** (as Waymo's rider screen emphasises pedestrians over scenery): brackets on
  people at the crossing, labels only on people in trouble, helped, or slow; none on cars.
- **Loading screen, simplified:** only a small walker crossing a zebra strip in the middle of the screen,
  with the status line under it (no title, facts, city or signal). The walker's position is the real
  load progress and it reaches the far side when the simulator is ready. The walk cycle has knees
  (straight in stance, bent just after toe-off), opposite arm swing and a hip that rises as the legs
  pass, and it advances with distance so the feet don't slide.

## 2026-12-19 · Aymen (street sound and signal tones)

- **Ambient busy street**, still made in code with Web Audio (no recordings, so no licences): a low
  traffic bed, tyre wash, cars passing from either side every 1 to 4 seconds with a slight pitch drop
  as they go by, and a distant horn now and then. Browsers only allow sound after a click or key, so it
  starts on the first one (dismissing the title card counts).
- **Starts quiet:** 25% the first time, then whatever the viewer last chose (saved in the browser).
  The control is top right, like a video player: a mute button, with a volume slider that opens on hover
  (always shown on touch screens). M still mutes.
- **Car light tones:** two rising notes when it turns green, two lower falling notes when it turns red,
  nothing for yellow. Only the right-hand (demonstrated) signal makes them, so compare mode doesn't
  double up. The pedestrian walk chirp stays as it was.

## 2026-12-19 · Aymen (name)

- **The project is now called Yeoyu** (여유, "leeway" or "time to spare"), chosen for the Korea–U.S. team.
  The team is still Team Buldak. GitHub repo `aymenawol/yeoyu` (the old URL redirects), Vercel project `yeoyu` at
  https://yeoyu-signal.vercel.app (`yeoyu.vercel.app` belongs to someone else; the old address redirects).
  The Python package keeps the name `crosswalk`.

## 2026-12-19 · Aymen (explaining the signals, help, cars camera, adding people)

- **Scenario card:** the first time a scenario appears in a visit, its card opens in the middle of the
  screen, then glides to the bottom left. After that it opens straight in the bottom left.
- **Signals explained in plain words:** "AI signal A" (our design, works under today's rules) and
  "AI signal B" (can also cut the flashing countdown short, needs a rule change) instead of
  "Adaptive A/B". The card has one sentence on the signal shown, and the menu says "works today" or
  "needs a rule change".
- **Help panel** behind a ? button under the volume control, written for the public: what the project is
  and why, each signal, what the colours mean, things to try, keys. The keys list left the dock.
- **Cars camera:** a driver's eye from the middle of the road, far enough back (and wide enough for the
  screen shape) to show the signal, the crossing and both kerbs. All cameras are in a drop-up whose
  button shows the current one.
- **Adding people is visible now:** an "Add person" button in the dock lights both kerbs amber; kerbs
  also light up under the mouse, and once per visit after the first card. The picker has labels. Amber
  means "yours": people you add get amber brackets and an "Added" label that pulses for a few seconds.

## 2026-12-19 · Aymen (skip to end, audio back, quieter marks)

- **Audio back to the first street mix** (before "louder and more frequent cars"), with the low rumble
  and the engine drone of passing cars about half as loud.
- **Added people:** only amber brackets and the "Added" label; the pulse is gone.
- **Kerbs:** pointer cursor and a "+ Add person" label at the mouse while over a kerb; the label hides
  once you click, until the mouse leaves the kerb.
- **Scenario card:** no dark backdrop behind it (its edge showed while the card moved); a stronger text
  shadow keeps it readable.
- **Skip to end:** a new `finish` message runs the whole scenario for each signal with the same seed
  (the same people as the live view; drop-ins are not counted) and returns the experiment totals. The
  results screen shows five numbers per signal, the better one in teal when comparing, over soft
  generated music (pad chords and a few bell notes) while the street fades down. Back resumes where it
  was; Restart starts the scenario again.- **Music always on (same day):** the soft music now plays under the street from the first click, not
  only on the results screen, with an on/off button (a note icon) between the volume control and help,
  key N, remembered between visits. The results screen only fades the street down.

## 2026-12-19 · Aymen (going public)

- **SinD site file kept local.** `config/sites/sind_tianjin.yaml` holds crosswalk coordinates taken from the
  SinD map, so it is not in the public repo or its history (dataset licence). Shadow mode still reads it
  from that path: get a copy from Andre. Co-author emails use GitHub noreply addresses.
- **Fresh public repo.** The original private repo is kept as `aymenawol/yeoyu-archive` with its pull
  requests; this public one starts from the cleaned history.

## 2026-12-19 · Aymen (wait cap to the tick; sound and captions)

- **Wait cap fixed to the tick.** The controller asked for the walk once the longest wait reached
  ped_max_wait_s minus yellow and all-red, but it only checks every tick and waits start between
  ticks, so WALK could show up to one tick (0.1 s) after the cap (a property test found 90.03 s against
  90). It now decides one tick early. `tests/controller/test_max_wait.py` forces the cap to be what
  serves people and checks it is never late.
- **No car sounds.** Passing cars and engines pulling away are removed; the rumble, tyre wash, air,
  distant horns and signal tones stay.
- **Music volume slider** next to the music button (opens on hover), 60% by default, about 2.5 times
  louder than before; remembered between visits.
- **Captions button** (key L) in the top-right stack hides the bottom-left text: the short captions, and
  scenario cards no longer open by themselves (I still shows one).
- **Street is the default camera.**
- **Instant drop-ins.** The view plays 1–2 s behind the simulator (it buffers ahead), so a new person
  used to appear only when playback caught up. `LiveSession` now keeps a snapshot every second; a
  drop-in sends the time on screen, the simulator rewinds to it (re-run ticks are identical, tested in
  `tests/live/test_rewind.py`), adds the person there, and the view drops the ticks it had past that
  point. A drop-in clears older snapshots so a later rewind never loses it.
- **Captions button replaced** by a small white "Hide" under the scenario card and under each caption;
  it hides both for the visit, and L brings them back.
- **Less text, more scene.** The top-left box keeps only the signal's name and "Left in the road at
  red"; the light state, countdown and time bar it repeated are left to the scene: the pole heads (walk,
  hand, countdown) and new floor LED strips at both kerb edges (green to walk, flashing as it ends, red
  to wait, as on Korean smart crosswalks), which read from any camera. The scenario card is now the
  signal name(s), the title, one line about the place and one line about the signal; the "watch" line,
  the left/right sentence and the colour key are gone.

