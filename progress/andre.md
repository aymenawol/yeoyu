# Andre — progress

Owns: public data, shadow mode, vision, replay viewer (Phases 3, 5; fitting in 4).

## 2026-12-13
- **Done:** nothing yet.
- **Next:** read `docs/plan.md` (changes listed at the top), accept the GitHub invite, email the Waterloo lab about contest use.
- **Blocked:** nothing.

## 2026-12-18
- **Done:** Workstream B Task 0, the contract commit (`04d8272`, pushed to `main`). It adds the seven files from `docs/contract.md`, the README layout and `CODEOWNERS` entries for `schemas/`, `fixtures/` and `report.py`, and the contract and workstream docs. Checks: `pytest` ran with 1 skipped (the integration test); `fixtures/sample_log.json` validates against `schemas/event_log.schema.json`; profiles give 25.7 / 27.0 / 35.6 s for 20 m. Dev setup in WSL: `uv venv -p 3.11 .venv`, then `uv pip install -e ".[dev]"`.
- **Next:** once Aymen has pulled `main`, branch `feat/demo-data` and start Task 1 (replay viewer). Start the SinD download and read its usage terms, which is still left over from Task 0.
- **Blocked:** Task 0 also needs Aymen to pull `main`. Open questions for Aymen (in `DECISIONS.md`): values for yellow, all-red and buffer, and how early return saves time if WALK equals `walk_min_s`.

## 2026-12-18 (later) · Workstream B Tasks 1–5 on `feat/demo-data`
- **Done:**
  - **Task 1, replay viewer** (`viewer/index.html`, offline, schema embedded). The fixture log plays to the end with its extension and early-return captions. A broken log shows a readable error list.
  - **Task 2, report** (`python -m crosswalk.report`). From `fixtures/sample_results.csv` it writes the headline chart, four per-scenario charts, a profile chart, sensitivity charts for `<scenario>@<param>=<value>` rows, and `summary.csv`.
  - **Task 3, SinD loader** (`python -m crosswalk.data.sind download|load`). The public sample 8_2_1 gives 27 crossings: E 5, N 6, S 2, W 14. Mean speed 1.239 m/s, 15th percentile 1.052; 14.8% are below 1.0 m/s. 13 crossings start on red. Ten crossings checked by hand against the raw CSV match exactly.
  - **Task 4, shadow mode** (`python -m crosswalk.shadow --recording 8_2_1 --controller stub`). It writes four schema-valid shadow logs, one per crosswalk (busiest 180 s), plus `results/shadow_summary.csv`. The south log plays in the viewer and jumps to its stranded event.
  - **Task 5, camera demo** (`python -m crosswalk.vision.demo`). Pexels clip 30935166, 419 frames. YOLO26s + ByteTrack on CPU runs at 1.27 frames/s for detection and tracking, 0.88 frames/s end to end (`results/vision_fps.csv`). 84 people tracked on the crosswalk, up to 44 at once. Output: `demo/annotated_pexels_30935166.mp4` plus three stills.
  - Tests: `pytest` gives 44 passed, 1 skipped (the integration test, waiting for the engine).
- **Next:**
  - Open the Pexels page by hand and add the creator's name to `config/sites/pexels_30935166.yaml`.
  - When Aymen's engine PR merges into `main`: `git merge main`, run `tests/test_integration.py`, then rerun shadow mode with the real controllers in place of the stub.
  - Pick the three demo replays.
  - Open the `feat/demo-data` PR (it merges second).
- **Blocked:**
  - The integration test and real-controller shadow runs need Aymen's engine.
  - Open for Aymen: the sweep naming `<scenario>@<param>=<value>`, plus the two earlier questions.
