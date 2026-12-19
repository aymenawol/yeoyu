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
