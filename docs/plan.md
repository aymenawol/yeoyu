# Adaptive crosswalk: technical plan

Team Buldak · DRUIC–UNLV Global AI Innovation Challenge · final January 5, 2027, 1:30 PM, UNLV AEB
Based on Andre's plan of December 12, 2026, with the changes agreed on December 13 (listed first).

## What changed from Andre's December 12 plan

1. **Two Claudes, two owners.** Aymen and Andre each run Claude Code on their own machine and work on separate parts of the repo (see Ownership). The plan's single-laptop default no longer applies.
2. **Ownership.** Aymen owns the controllers, the simulator, the experiments and the crosswalk fix report (Phases 1 and 2). Andre owns the public data, shadow mode, the camera pipeline and the replay viewer (Phases 3 and 5). Phase 0 and the freeze are shared.
3. **Crosswalk fix report is back in scope (Must).** Crossings where extensions keep hitting `ext_max_s` are flagged with a recommended physical fix. This was in the original team idea and is a cheap differentiator.
4. **Event profile and emergency preemption move to Stretch now,** not only when behind schedule.
5. **Real footage, demo only.** Free public clips carry the camera demo (first choice: Mixkit "Busy intersection aerial view"). The Korean team is asked for one optional Daejeon clip and someone may film one clip near UNLV. Neither is used for statistics.
6. **Progress is split per person** (`progress/aymen.md`, `progress/andre.md`) and `DECISIONS.md` is append-only, dated and signed, to avoid daily merge conflicts.
7. **Generated results are not committed until the December 30 freeze.** Each person regenerates them with one command.
8. **GPU available.** Aymen's laptop (Windows 11) has an RTX 3050, so vision can use `yolo26s` instead of the CPU fallback.
9. **Repo name** is `yeoyu` (renamed from `yeoyu` on 2026-12-19).
10. **Facts to verify before they reach a slide** are listed at the end.
11. **Dec 23 (KST) team meeting expectation:** controllers and simulator charts plus first public-data observations, not the finished viewer.

## Summary

One Python repo with four parts: a signal controller, a simulator that scores it against today's signals, a check against public real-world trajectory data, and a replay demo for January 5. The evidence is simulation-first. The camera step is a demo on one or two clips.

- **Deadline.** Deck draft due December 31. Final January 5, 2027: 15 minutes of presentation and 5 of Q&A.
- **What the judges score.** Creativity 25, feasibility 25, problem definition 20, collaboration 20 (pre-evaluated from intermediate reports), presentation 10. The organisers want feasible solutions, not concepts alone, so the plan produces measured results from a working prototype.
- **Positioning.** Cameras that extend the walk signal for slow walkers already run in several Korean cities and are funded for 16 Fremont Street intersections. This project's distinct claims: timing that moves both ways (extra seconds for slow walkers, unused seconds returned to cars), group formation, the crosswalk fix report, and a side-by-side test under Korean and US timing rules.
- **Core design choice.** One controller module drives everything. The simulator calls it, and recorded real-world trajectories are replayed through it in shadow mode. No logic is written twice.
- **Not built.** No connection to real signal hardware, no custom model training, no reinforcement learning, no multi-intersection coordination.

## Research findings

### Signal timing rules the controller must respect

| Rule | Value | Use in the build |
|---|---|---|
| US clearance walking speed | 3.5 ft/s (1.07 m/s); 3.0 ft/s (0.91 m/s) across walk plus clearance, or where slower walkers are common | US profile defaults |
| US walk interval | At least 7 s in the normal case | `walk_min_s` |
| Korea standard | 7 s entry time plus 1 s per metre (1.0 m/s) | KR profile defaults |
| Korea protection zones | 0.7 m/s in child and senior zones; a 20 m crossing gets 27 s normally and up to 36 s in a zone | KR_PROTECTED profile |

### Systems that already exist

| System | What it does | What it does not do |
|---|---|---|
| Jongno-gu, Seoul (Dec 2025) | AI camera detects slow walkers and extends the walk signal by up to 6 s | No shortening, no grouping |
| Yongin (2026) | Extension at 29 school crossings, 17 more planned; jaywalking voice warning, right-turn alert | Same |
| Ulsan (2022) | Recognises wheelchairs and mobility aids, extends when the crossing is not finished | Same |
| Las Vegas, Fremont Street | $1.4M federal grant, 16 intersections, two-year pilot; detection could replace the push button | Public descriptions do not mention returning time to vehicles |
| Singapore Green Man+ | Seniors tap a card for 3 to 13 extra seconds at over 1,000 crossings | Needs a card; no sensing |
| RTC Southern Nevada analytics | AI video analytics at 20 intersections, 92.2% detection accuracy reported | Analytics only, not signal control |

### Problem size

- Korea: 920 pedestrians died in 2024, 616 of them (67%) aged 65 or older.
- Clark County: 83 pedestrian deaths in 2025, down from 97 in 2024.
- Korean field data: older walkers' 15th-percentile speed 0.85 m/s, 0.73 m/s with a cane or wheelchair, against a 1.0 m/s general standard.
- The slower 0.7 m/s rule applies only inside protection zones, which leaves people in the crosswalk at red on ordinary roads. An adaptive signal closes that gap without slowing every cycle.

### Tools

- **Detection and tracking.** Ultralytics YOLO with its built-in tracker, version pinned. AGPL-3.0: fine for a contest, a cost to note for commercial use.
- **Speed.** Four-point perspective transform to ground metres, checked against stopwatch timings.
- **Simulation.** Small custom simulator; SUMO stays an optional cross-check.

## Ownership

| Area | Owner | Phases |
|---|---|---|
| `src/crosswalk/types.py`, `config/profiles.yaml` | Shared, changes by PR both have seen | 0 |
| `src/crosswalk/controller/` | Aymen | 1 |
| `src/crosswalk/sim/`, `experiments.py` | Aymen | 2, 4 (rerun) |
| `src/crosswalk/fix_report.py` | Aymen | 2 |
| `src/crosswalk/data/`, `shadow.py` | Andre | 3, 4 (fitting) |
| `src/crosswalk/vision/` | Andre | 5 |
| `viewer/` | Andre | 5 |
| `report.py`, freeze, README commands | Shared | 6 |

## Scope for January 5

| Idea | Tier | How it is delivered |
|---|---|---|
| Slow walker gets more time | Must | Controller rule, simulated, and replayed on recorded trajectories in shadow mode |
| No pedestrians waiting: cars do not stop | Must | Camera-based call replaces the button; phase skipped when the waiting zone is empty |
| Fast crosser and nobody else: shorten | Must | Two variants: shorten WALK only (A), and shorten clearance too (B, needs a rule change) |
| Wait for a group to form | Must | Group hold with a hard maximum wait |
| Crosswalk fix report | Must | Crossings that keep hitting `ext_max_s` flagged with a recommended physical fix |
| Simulation with varied situations | Must | Scenarios × five controllers × 30 seeds |
| Real observations: who rushes, who is left at red | Must | Measured from SinD, which includes signal states |
| Compare simulation with real recordings | Must | Calibrated on half of the SinD recordings, validated on the other half |
| Korea and Las Vegas | Must | Same simulated crowd under KR, KR_PROTECTED and US profiles |
| AI tracks people and their speed | Should | Demo on one or two clips: detection, tracking, ground speed |
| Nearby events, emergency preemption | Stretch | Event calendar file switches the controller profile; preemption simulated |
| Car start-up delay after green | Stretch | Textbook placeholder with a sensitivity sweep |
| Favour the busier street | Stretch | Two-phase intersection, green split by queue length |
| SUMO cross-check | Stretch | Same controller in SUMO on one scenario |

Cut order if behind: SUMO, busier street, start-up delay, events, camera demo. The Must rows alone support the full pitch.

## Architecture

Python 3.11+, one repo; the controller is the only place decisions are made. The simulator and the data/video pipeline both produce the same `Observation` objects and receive the same `SignalCommand` back.

1. **Vision** turns a clip into pedestrian tracks in ground metres. Demo only.
2. **Observation builder** turns tracks (real or simulated) into what a controller may know: who is waiting, who is in the crosswalk, remaining distance, smoothed speed, vehicle queue length.
3. **Controller** is a pure function of observation, clock and config. It returns the next signal state.
4. **Simulator** generates pedestrians and vehicles, steps time in 0.1 s ticks, calls the controller, logs every event.
5. **Shadow mode** feeds recorded trajectories and signal states into the controller and records where it would have acted differently.
6. **Experiments** run scenarios across controllers and seeds, then write CSV results and charts.
7. **Fix report** reads experiment and shadow logs and ranks crossings that need a physical change.
8. **Viewer** is one static HTML file that replays a JSON event log.

```
yeoyu/
  CLAUDE.md  DECISIONS.md  README.md
  progress/aymen.md  progress/andre.md
  docs/plan.md
  config/profiles.yaml  scenarios.yaml  events.yaml  sites/<clip>.yaml
  src/crosswalk/
    types.py
    controller/   fixed.py actuated.py extend_only.py adaptive.py
    sim/          world.py pedestrians.py vehicles.py runner.py
    data/         sind.py waterloo.py purdue.py crossings.py
    vision/       detect_track.py calibrate.py speed.py events.py
    shadow.py  experiments.py  fix_report.py  report.py
  viewer/index.html
  data/raw/  data/tracks/  results/   (git-ignored until the freeze)
  tests/
```

Libraries: ultralytics (pinned), opencv-python, numpy, pandas, pydantic, pyyaml, matplotlib, pytest, hypothesis. The viewer is plain canvas JavaScript with no build step.

**Custom simulator over SUMO:** one crosswalk is about 400 lines, runs an hour of traffic in under a second, and is fully seedable. **Replay viewer over a live app:** results are generated once and replayed, so the demo cannot crash on stage.

## Signal control logic

A rule-based state machine with a fixed safety envelope. AI supplies the measurements; rules a traffic engineer can read make the decisions. A camera failure falls back to today's fixed timing.

Phase cycle: vehicle green, yellow, all red, WALK, flashing clearance, buffer, back to vehicle green. Yellow, all-red and buffer are never adapted.

1. **Call by camera.** A pedestrian phase is requested only when someone stands in the waiting zone.
2. **Group hold.** After the first arrival, serve the phase when the waiting count reaches `group_size`, the longest wait reaches `hold_max_s`, the vehicle queue is empty, or a slow-walker flag is set. No one waits past `ped_max_wait_s`.
3. **Predictive extension.** For each person in the crosswalk, time needed = remaining distance / smoothed speed (speed floored at 0.3 m/s). If the largest time needed plus 2 s exceeds the time left, add the difference, up to `ext_max_s` per cycle. Compute from step-off so WALK lengthens early and the countdown never jumps.
4. **Late entrants** are protected by the buffer but draw from the same `ext_max_s` budget.
5. **Early return.** When the crosswalk and waiting zones are empty, no one is within `approach_zone_m`, and `walk_min_s` has been served, end WALK. Variant B also ends the remaining clearance.
6. **Event profile (stretch).** `events.yaml` swaps parameters for a time window; an emergency flag finishes any clearance, then holds green on the emergency approach.
7. **Fallback.** If detection health drops, run the fixed-time plan and log the reason.
8. **Busier street (stretch).** With two vehicle phases, split green by queue length within bounds.

### Parameters

| Parameter | Default | Basis |
|---|---|---|
| `design_speed_mps` | 1.07 (US), 1.0 (KR), 0.7 (KR_PROTECTED) | Standards above |
| `walk_min_s` | 7 | US walk interval and Korean entry time |
| Base pedestrian time | `walk_min_s + length / design_speed` | Both countries' formula shape |
| `ext_max_s` | 6; sweep 3 to 13 | Jongno cap; Singapore range |
| `group_size` | 4; sweep 2 to 8 | Assumption |
| `hold_max_s` | 30; sweep 15 to 60 | Assumption |
| `ped_max_wait_s` | 90 | Assumption; not above the fixed baseline's worst wait |
| `veh_min_green_s` | 15 | Assumption |
| `approach_zone_m` | 8 | Assumption, about 6 s of walking |
| `fix_cap_hit_rate` | 20% of cycles; sweep 10 to 40% | Assumption; threshold for the fix report |

Every assumption goes in `DECISIONS.md` with a sensitivity sweep, so "why 30 seconds" is answered with a chart.

### Safety invariants (property-based tests, every controller, every random scenario)

- WALK is never shorter than `walk_min_s`; yellow, all-red and buffer are never shortened.
- Total extension per cycle never exceeds `ext_max_s`.
- No pedestrian waits longer than `ped_max_wait_s`; vehicles always get `veh_min_green_s`.
- Vehicle green never starts while the observation shows a person in the crosswalk, unless the extension budget is spent; each such case is logged as a stranded event.
- With detection health forced to zero, output equals the fixed-time controller exactly.

### Regulatory caveat for Variant B

Clearance time is set from crossing length and a design speed in both countries, and US countdowns show the seconds left. Cutting clearance short is outside current practice. Variant A (skip unused phases, shorten WALK only) is the deployable product; Variant B is a proposal needing an approved field experiment. A mentor should confirm this reading before the deck is final.

### Crosswalk fix report

For each simulated scenario and each replayed recording, count cycles where the extension budget ran out. Above `fix_cap_hit_rate`, flag the crossing. Recommendation by cause: long crossing → pedestrian refuge island or curb extensions; turning-vehicle conflicts → leading pedestrian interval; high slow-walker share → protection-zone timing. Output `results/fix_report.csv` and one chart for the deck.

## Vision pipeline (demo)

No statistics come from this pipeline. Steps 2, 3, 4 and 7 run on one or two clips and report frames per second.

1. **Site file** per clip: crosswalk length, four corners in pixels, waiting-zone and stop-line polygons, frame rate, signal timeline. Small click-to-mark and keypress tools.
2. **Detect and track** people and vehicles; save track ID, class, box, confidence per frame.
3. **Ground position**: bottom-centre of each box through the homography to metres.
4. **Smoothing**: median over 0.5 s, speed over a 1 s window, drop tracks under 2 s, stitch gaps under 1 s and 1 m.
5. **Crossing events** joined to the signal timeline.
6. **Vehicle start-up delay** after green (stretch).
7. **Annotated video**: boxes, speed labels and a "time needed vs time left" bar, red when the person will not make it. The demo centrepiece.

**Clips.** First choice: Mixkit "Busy intersection aerial view" (free licence, fixed high drone view, 60 s). Others: Mixkit crowd junction, Pexels aerial crossing, Wikimedia Shibuya (CC BY-SA). Optional local clips: Daejeon (Korean team) and near UNLV, wide shots from public property, faces blurred.

**Privacy.** Store tracks and aggregates only; raw video stays out of the repo; blur faces in anything shown.

## Simulation

Question: against today's signals and against extension-only systems, how many people are left in the road at red, and what does it cost drivers?

- **Geometry.** One crosswalk, default 20 m.
- **Pedestrians.** Poisson arrivals on both kerbs. Types with their own speed, reaction time and compliance: adult, older adult, mobility aid, child, tourist group, distracted. Starting speeds: older 15th percentile 0.85 m/s, mobility aid 0.73 m/s, adults around 1.3 m/s mean.
- **Vehicles.** Poisson arrivals per lane; queue discharges after a start-up delay with fixed headway (about 2 s each, labelled textbook placeholders, swept).
- **Sensing noise.** Gaussian position error and per-tick miss probability; run with noise on and off.
- **Time step** 0.1 s, fixed seed per run.

### Controllers compared

| Controller | Behaviour | Represents |
|---|---|---|
| `fixed` | Pedestrian phase every cycle, standard length | Most signals today |
| `actuated` | Button call, standard length | Push-button crossings |
| `extend_only` | Camera call, extension up to `ext_max_s` | Deployed Korean systems, Fremont description |
| `adaptive_A` | Rules 1–5 and 7, WALK-only early return | This project, deployable |
| `adaptive_B` | Adds early end of clearance | This project, proposal |

### Scenarios

| Scenario | Pedestrians | Vehicles | Tests |
|---|---|---|---|
| Quiet night | 20/h | Low | Phase skipping, early return |
| Commute peak | 300/h | High | Group hold vs vehicle delay |
| Senior zone | 150/h, 40% older or mobility aid | Medium | Extension, stranded rate, fix report |
| School release | Burst of children for 15 min | Medium | Bursts, group hold |
| Strip tourists | 600/h, large groups, 15% distracted | High | Crowding, late entrants |
| Bad sensing | Senior zone with 20% missed detections | Medium | Fallback, robustness |
| Event egress (stretch) | Surge to 2,000/h for 20 min | High | Event profile |
| Emergency vehicle (stretch) | Commute peak plus two preemptions | High | Preemption safety |

### Metrics

Stranded rate (primary), pedestrian wait (mean, p95, max), vehicle delay (mean, max queue), returned green (s/h), extension use, cap-hit rate (feeds the fix report). Each scenario × controller runs 30 seeds of one simulated hour; report means with 95% confidence intervals. Headline chart: stranded rate against vehicle delay, one point per controller per scenario. Claim to test: `adaptive_A` matches `extend_only` on stranded rate with lower vehicle delay.

## Real-data check

| Dataset | Contents | Used for | Limits |
|---|---|---|---|
| SinD | Drone trajectories at signalised intersections with light states | Speeds, stranded and rush rates, shadow mode, calibration | Chinese cities; access by email application from a university address (Aymen, Dec 13) |
| Waterloo crosswalk | 1 h overhead drone video with tracks | North American speeds; possible demo clip | Licence not stated; email the lab |
| Purdue crosswalk | Tracks from 3+ h bird's-eye video, CC0 | Freely reusable speeds | Unsignalised, no video |

Observations from SinD: speed distribution vs 1.0 and 1.07 m/s; share still in the crosswalk at signal end; late entrants and runners; empty-phase seconds per hour; group size and wait.

**Shadow mode.** Replay each recording through `extend_only` and `adaptive_A` against the recorded signal: cycles extended, stranded people covered, seconds returned. It is a counterfactual; say so on the slide.

**Calibration.** Fit speed, arrivals, group size and compliance on half the recordings; run `fixed` with the held-out timing; compare stranded rate, crossing time and empty-phase seconds (target within 20%, report the real gap); rerun experiments with calibrated values.

**Honesty rules.** Label every result as simulated, replayed on public data, or published by others. If SinD is not available by December 17, use Waterloo and Purdue for speeds and label the simulator uncalibrated.

## Build phases

No phase starts until the previous acceptance check passes. Code freezes December 30.

| Phase | Owner | Dates | Builds | Done when |
|---|---|---|---|---|
| 0 Setup | Both | Dec 14 | `types.py`, profiles, `fixed` controller, test runner, CI | pytest runs in CI; profiles print base time for 20 m (US 25.7 s, KR 27 s, KR_PROTECTED 35.6 s) |
| 1 Controllers | Aymen | Dec 14–16 | `actuated`, `extend_only`, `adaptive_A`, `adaptive_B`, unit and property tests | All invariants pass on 1,000 random scenarios; forced fallback equals fixed |
| 2 Simulator | Aymen | Dec 16–19 | World, pedestrians, vehicles, noise, experiment runner, fix report, first charts | Scenarios × controllers × 30 seeds under 10 min; lone 1.0 m/s walker on 20 m crosses in 20 s; headline chart exists |
| 3 Public data | Andre | Dec 17–20 | SinD/Waterloo/Purdue loaders, crossing extraction, observations report | Crossings table for one SinD recording; ten hand-checked crossings match; speed chart renders |
| 4 Calibration + shadow | Andre fits, Aymen reruns | Dec 20–23 | Fitting, validation, shadow mode, profile comparison | Validation table and shadow summary exist; experiments rerun |
| 5 Viewer + demo | Andre | Dec 22–27 | Replay viewer, three replays, camera demo on one clip, 90 s video | Viewer plays offline; annotated clip renders; shown Dec 27 |
| 6 Freeze | Both | Dec 28–30 | Final charts, numbers sheet, README with every command | Fresh clone reproduces every chart with one command; freeze tag |

January 1 to 4: rehearsal and bug fixes only.

## Working with two Claudes

1. Each person works on a branch named `<name>/<phase>-<step>` and merges small pull requests into `main` at least daily. `main` always passes tests.
2. CI runs pytest on every pull request.
3. Changes to `types.py` or `config/profiles.yaml` need a pull request the other person has seen.
4. Each session: `git pull`, read `CLAUDE.md`, `DECISIONS.md` and your own progress file; end by updating your progress file and posting a two-line update in Discord.

## People tasks while the code is built

| Task | Owner | By |
|---|---|---|
| Send the SinD application (UNLV email) | Aymen | Dec 13 |
| Email the Waterloo lab about contest use | Andre | Dec 15 |
| Korean timing rules and walking-speed studies for the deck | Korean team | Dec 20 |
| Optional Daejeon crosswalk clip (footbridge, steady, 3–5 min, no close-ups) | Korean team | Dec 20 |
| US and Nevada timing rules, Fremont pilot details | UNLV members | Dec 20 |
| Confirm the Variant B regulatory reading with a mentor | Team leaders | Dec 20 |
| Cost estimate per crosswalk (camera + edge computer) | Korean team | Dec 23 |
| Deck, executive summary, cost and deployment slides | Korean team with Aymen and Andre | Dec 31 |

## Demo and deliverables

| Rubric item | Points | Evidence |
|---|---|---|
| Problem definition | 20 | Fatality figures, both countries' timing formulas, stranded and rush rates from public data |
| Creativity | 25 | Existing-systems table; `extend_only` vs `adaptive_A` returned-green chart; group hold; fix report |
| Feasibility | 25 | Shadow mode on real trajectories; camera demo; auditable rules and fallback; noise-robustness chart; fps; cost and privacy slide |
| Presentation | 10 | 90 s demo video, replay viewer, sensitivity charts |
| Collaboration | 20 | Standards research, data checks, Daejeon clip and validation split across both countries, in the Dec 13 and Dec 27 minutes |

Files for the deck: `results/headline.png`, `results/observations_by_country.csv`, `results/shadow_summary.csv`, `results/validation.csv`, `results/fix_report.csv`, `results/sensitivity_*.png`, `demo/annotated_<clip>.mp4`, `demo/demo_90s.mp4`, `viewer/index.html` (three replays), `results/numbers.md`.

### Suggested 15-minute flow

1. Problem, local numbers, one clip of a person caught at red (2 min)
2. What exists and what it leaves out (2 min)
3. The system on the annotated video (3 min)
4. Results: headline, shadow mode, Korean vs US timing, fix report (4 min)
5. Feasibility: rules, fallback, privacy, cost, Variant B caveat (2 min)
6. Next steps: a field-trial pitch to the city pilot teams (2 min)

Aymen leads; each Korean member takes a short scripted part (rules require both countries to present).

## Risks and fallbacks

| Risk | Fallback |
|---|---|
| SinD access refused or slow | Waterloo and Purdue for speeds; label the simulator uncalibrated |
| A judge says this already exists | Name the existing systems first; show `extend_only` losing to `adaptive_A` on vehicle delay |
| Little vehicle benefit | Report it; lead with stranded-rate reduction and phase skipping at low-volume sites |
| No Korean or Las Vegas field data | Say it first: simulated and checked on public recordings; a field study is the next step |
| Tracker loses people in crowds | Report recall per clip; crowded clips for qualitative demo only |
| Variant B challenged | Variant A is the product; B is future work |
| Scope creep | Cut order above; freeze Dec 30 |
| Claude sessions lose context | Progress files and DECISIONS.md read first every session |

## Decisions on the open questions

| Question | Decision |
|---|---|
| How Claude runs | Claude Code on each owner's machine; Aymen's has an RTX 3050 |
| Filming | Not required; optional Daejeon and UNLV clips for the demo only |
| One crosswalk or intersection | Single crossing; busier street is stretch |
| Variant B | Future work; A is the product |
| Positioning | "The next step beyond extension-only crossings", naming existing systems openly |
| Event awareness | Calendar file, stretch |
| On stage | Recorded demo video plus offline replay viewer |
| Handout | This file for Claude; a short English brief for the team later |

## Facts to verify before they reach a slide

Each needs a source link in `results/numbers.md` or it does not go in the deck: the Ultralytics model and release details; Korea's 2024 pedestrian deaths (920, 616 aged 65+); Clark County 2025 and 2024 deaths (83, 97); the Jongno, Yongin and Ulsan system details; the $1.4M Fremont grant and pilot status; RTC's 92.2% accuracy; the KITS walking-speed figures; the Seoul 27 s / 36 s example.
