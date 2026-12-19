# Yeoyu

*Yeoyu* (여유, "YUH-yoo") is Korean for leeway: having enough time. That is what the signal gives
every pedestrian.

**Try it in your browser: https://yeoyu-signal.vercel.app**

**Team Buldak — DRUIC–UNLV Global AI Innovation Challenge (Korea–U.S.), final on January 5, 2027 at UNLV.**
Project title: *AI-Powered Integrated Traffic Signal Optimization System*.

## The problem

Crosswalk signals are timed for an average walker. Older people, wheelchair users, people with
canes or strollers, and children are often slower, so the light changes while they are still in the
road. Cameras that add a few seconds for slow walkers already exist in some Korean cities and a
Las Vegas pilot, but they only ever add time, so drivers pay for it on every cycle.

## What we are building

A crosswalk signal whose timing moves both ways:

- **More time when someone needs it.** A camera and AI vision model track each person and their
  walking speed. If someone will not reach the far curb in time, the signal adds seconds, up to a cap.
- **Time back when nobody needs it.** An empty waiting zone means no walk phase; an empty crosswalk
  ends the walk early. Small groups are gathered so one walk phase serves several people.
- **A fix list for the city.** Crosswalks where the extra time keeps running out are flagged for a
  physical change, such as a refuge island or a shorter crossing.
- **Safe by default.** Rules a traffic engineer can audit make every decision, and the signal falls
  back to normal timing whenever the camera is unsure.

## How we prove it

- **Simulation.** One crosswalk, many situations (night, rush hour, senior zone, school release,
  tourist crowds, bad sensing), five controllers from today's fixed signal to ours, 30 runs each,
  under Korean and US timing rules. Main measures: people left in the road at red, and delay for cars.
- **Real people.** Public drone recordings of real intersections are replayed through the controller
  to show what it would have done, and used to calibrate the simulator.
- **Camera demo.** The vision model running on a real crosswalk clip, showing each person's speed and
  whether they will make it.

## Layout

| Path | What | Owner |
|---|---|---|
| `src/crosswalk/types.py`, `config/profiles.yaml` | Shared interfaces and timing rules | Both |
| `schemas/`, `fixtures/` | Event-log schema, sample log and sample results both branches test against | Both |
| `src/crosswalk/controller/`, `sim/`, `experiments.py`, `fix_report.py` | Signal controllers, simulator, experiments, fix report | Aymen |
| `src/crosswalk/data/`, `shadow.py`, `report.py`, `vision/`, `viewer/` | Public data, replay of real people, charts, camera pipeline, replay viewer | Andre |
| `sim3d/`, `src/crosswalk/live.py`, `src/crosswalk/sim/live.py` | Live 3D simulator for the stage demo (three.js, vendored) and its server | Aymen |
| `docs/plan.md` | Full technical plan | Both |
| `CLAUDE.md`, `DECISIONS.md`, `progress/` | Rules for Claude, decision log, per-person progress | Both |

Data, video and generated results are not committed.

## Team

- **Aymen, Andre (UNLV):** build the system.
- **Seongha, Jaein, Yuna, Min (Korea):** Korean research and data, optional Daejeon footage, cost
  estimate, slides.

## Commands

**Live 3D demo, one command:** `python -m crosswalk.live`, then open http://127.0.0.1:8770
(it opens by itself). No internet needed. See [Live 3D simulator](#live-3d-simulator) below.

Added as each phase lands. Setup: `uv venv -p 3.11 .venv`, then `uv pip install -e ".[dev]"`
(add `,vision` for the camera demo).

### Controllers, simulator, experiments, fix report (Aymen)

| Command | Writes |
|---|---|
| `python -m crosswalk.experiments --quick` | `results/results.csv` (3 scenarios × 5 controllers × 3 seeds, KR) and `results/logs/<scenario>__<controller>__KR.json` |
| `python -m crosswalk.experiments` | Full run: 9 scenarios × 5 controllers × 30 seeds × 3 profiles, plus sweeps (`<scenario>@<param>=<value>`), and the replay logs |
| `python -m crosswalk.fix_report` | `results/fix_report.csv`: scenarios ranked by cap-hit rate, with a suggested change and its reason |

### Data, shadow mode, report, viewer, camera demo (Andre)

| Command | Writes |
|---|---|
| `python -m crosswalk.data.sind download` | SinD v1.0 public sample (Tianjin 8_2_1) into `data/raw/sind/` |
| `python -m crosswalk.data.sind load --recording 8_2_1` | `data/tracks/sind_8_2_1_*`, `results/observations_sind.csv`, `results/speeds_sind_8_2_1.png` |
| `python -m crosswalk.shadow --recording 8_2_1 --controller stub` | `results/logs/shadow_8_2_1_<crosswalk>_stub_KR.json`, `results/shadow_summary.csv` |
| `python -m crosswalk.report --results <results.csv>` | `results/headline.png`, `scenario_*.png`, `profiles.png`, `sensitivity_*.png`, `summary.csv` |
| `python -m crosswalk.vision.demo` | `demo/annotated_pexels_30935166.mp4`, `results/vision_fps.csv` (clip download link in `config/sites/pexels_30935166.yaml`) |

Replay viewer: open `viewer/index.html` in a browser and load any event log (works offline).

### Live 3D simulator (Aymen)

`python -m crosswalk.live` (options: `--port 8770`, `--no-browser`) serves `sim3d/` and runs the real
simulator and controllers live behind it. Use Chrome or Edge on the laptop's RTX GPU, full screen (F).

- **Live:** pick a scenario and a controller. People and cars come from the simulator tick by tick.
- **Replay:** plays any `results/logs/*.json` (run `python -m crosswalk.experiments --quick` first),
  including the recorded SinD crossings. Replay is the on-stage fallback: you can also drag a log
  file onto the page.
- **Compare:** the same people under today's fixed timing (left) and the chosen controller (right).
- **Click a kerb** (live mode) to drop in a slow walker, a wheelchair user, a child or a group.
- **On-screen graphics, broadcast style:** a small scorebug per view (which signal, its state, a
  countdown, and how many people were left in the road at red); a lower third for a few seconds when
  the signal decides something; and a title card when a scenario starts. People at the crossing get
  corner brackets: red means they won't make it, teal means the light just gave them extra time, and
  only those people and slow walkers get a speed label. Cars get no marks.

| Key | Does |
|---|---|
| Space | Play / pause |
| ← / → | Back / forward 5 s (scrub bar in the dock) |
| 1–6 | Street, cars (driver's eye, middle of the road), signal close-up, overhead, slow orbit, free camera (drag to orbit). Also in the camera drop-up in the dock |
| A | Add a person: kerbs light up amber, click one, pick who. People you add get amber brackets and an "Added" label |
| E | Skip to end: totals for the whole hour for each signal. Back returns to the crossing; Restart starts over |
| ? | About and help panel (also the ? button under the volume control) |
| C | Side by side with fixed timing |
| D | Debug: speeds over heads, phase and queue panel (for Q&A) |
| H | Hide the controls (they also fade when the mouse is still) |
| T | Hide or show the boxes and text panels |
| I | Show or hide the scenario card |
| M | Mute / unmute (volume slider top right) |
| N | Soft background music on / off (on by default; the note button top right, with its own volume slider on hover) |
| L | Captions on / off: the short captions and scenario cards in the bottom left |
| F | Full screen |

### Web version (runs in any browser, no server)

`python -m crosswalk.web` writes `dist/web/`, static files that run the same simulator and controllers
in the browser with [Pyodide](https://pyodide.org) (Python compiled to WebAssembly, loaded from its CDN).
A loading screen covers the first download of about 10 MB; after that the browser caches it. Add
`--serve` to try it at http://127.0.0.1:8771. Replay mode in the web build has a few simulated runs;
SinD-derived logs are never included, because the dataset's licence does not allow redistribution.
**Live at https://yeoyu-signal.vercel.app** (Vercel project `yeoyu` on Aymen's
personal account). To redeploy after a change, with `VERCEL_TOKEN`, `VERCEL_ORG_ID` and
`VERCEL_PROJECT_ID` in `.env.local`:

```
python -m crosswalk.web
cd dist/web && npx vercel deploy --prod --yes --token $VERCEL_TOKEN
```
