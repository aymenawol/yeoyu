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
