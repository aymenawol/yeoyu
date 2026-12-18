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
