# Buldak Safe Crossing — rules for Claude

Team Buldak's entry for the DRUIC–UNLV Global AI Innovation Challenge (final January 5, 2027).
The full plan is `docs/plan.md`. Read it before any phase work.

## Every session

1. `git pull`, then read this file, `DECISIONS.md` and your owner's progress file (`progress/aymen.md` or `progress/andre.md`).
2. Work on one phase step at a time, on a branch named `<name>/<phase>-<step>`.
3. Run the step's acceptance check and show its real output before moving on.
4. End by updating your progress file (done, next, blocked) and committing.

## Ownership

Only change files in your owner's area (table in `docs/plan.md` → Ownership). Aymen: controller, sim, experiments, fix report. Andre: data, shadow mode, vision, viewer. `src/crosswalk/types.py` and `config/profiles.yaml` are shared: change them only through a pull request the other person has seen.

## Rules

1. Write controller tests before controller code. Run the full test suite after every change. `main` always passes.
2. Never invent data, results or citations. Every number in a report comes from a file in `results/` produced by a command listed in the README.
3. Record each assumption, parameter default and dependency in `DECISIONS.md`: append only, dated, with who decided and why.
4. Keep the controller package free of imports from `sim`, `data` and `vision`.
5. Put all tunable values in YAML under `config/`. Use fixed random seeds everywhere.
6. Ask before changing scope, changing a safety invariant, or deleting anything in `data/`.
7. If a check fails twice, stop and report what was tried, what happened, and two options.
8. Commit after each completed step. Small pull requests into `main`, at least daily.
9. Prefer the simplest version that passes the check. Stretch items wait until Phase 6 is done.
10. Never commit video, datasets, model weights, `results/` (until the freeze) or any `.env*` file.
