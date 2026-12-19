# Buldak Safe Crossing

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
| `docs/plan.md` | Full technical plan | Both |
| `CLAUDE.md`, `DECISIONS.md`, `progress/` | Rules for Claude, decision log, per-person progress | Both |

Data, video and generated results are not committed.

## Team

- **Aymen, Andre (UNLV):** build the system.
- **Seongha, Jaein, Yuna, Min (Korea):** Korean research and data, optional Daejeon footage, cost
  estimate, slides.

## Commands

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
