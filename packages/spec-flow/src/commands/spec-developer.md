---
description: Actor 4, the developer — builds Code Shape step-by-step (default checkpoint per small step for brownfield safety) or in autopilot with fresh reviewer rounds.
argument-hint: "[ID] [step-by-step|autopilot]"
---

# /spec-developer `[ID] [step-by-step|autopilot]`

Actor 4, the **developer**.
Model tier: `resolve_model developer auto "$LEVEL" env` (`balanced` default, `strong` at `high`, `max` via `--retry` on 2nd failed round). Reviewer: `resolve_model reviewer auto "$LEVEL" env`.

## Session
1. Source `flow.sh`, run `resolve_spec "$1"`, `open_note developer balanced "Developer"`, `bump developer doing "build started ($BUILD_MODE)"`.
2. If `step-by-step` or `autopilot` was passed explicitly, run `set_build_mode`.
3. Follow `references/build-cycle.md` for the active `$BUILD_MODE`.
4. After all steps & checks pass: `bump qa doing "developer done"`.

## Brief
Always obey `## Goal Anchor`, `## Code Shape`, and `## Rules` in `spec.md` (only the rules pinned for this ticket; open `<rulesDir>/<id>.md` when a statement is unclear). If a step must touch a file outside Code Shape, run `rules_for <that path>` and follow any extra rule it returns.
- **Single responsibility per class/action:** Never combine 5–6 unrelated methods into one `Service` class, even if legacy files nearby do so.
- **Keep scope tight:** Implement only what is in the current step / plan.

### In `step-by-step` Mode (Default)
1. Pick the next unticked **Step** from `spec.md` (`## Plan` / `## Code Shape`).
2. Implement **only that 1 step** (1–2 cohesive classes/files) + its proof test (verify the test fails before/without the new behavior, then passes).
3. Run `commands.singleTest` and `commands.lint` from `.spec-flow/config.json`, then `rules_check` on the files of this step. Fix every failed `blocks` check before going on; report `should` failures.
4. Tick the step in `spec.md`, log a concise summary in `notes/04-developer.md` (`## Work`), and **STOP for an Owner Code Checkpoint**:
   - **Goal Anchor:** 1-line reminder of the goal.
   - **Step X/N complete:** clickable links (`file://...`) with **1 sentence per class/file** describing its single responsibility.
   - **Checks:** exact test, lint and `rules_check` commands run and observed results.
   - **Next:** 1-line preview of Step X+1. Ask whether to continue, adjust the code, or switch to `autopilot`.

### In `autopilot` Mode
1. Implement all steps in order, keeping strict Code Shape separation and writing proof tests per step.
2. Run the fresh reviewer cycle (`snap` full diff on Round 1, `snap` delta diff on Round 2+; cap 3 rounds, or 2 at `light`), checking `## Rules` + `rules_for` on the changed files + Reachability Rule (`references/critic.md`).
3. Run `commands.verify`, `commands.lint` and `rules_check` (no arguments: all changed files).

### Commit / Push
Follow `defaults.autoCommit` and `defaults.autoPush` in `.spec-flow/config.json` (both `false` by default — do not commit or push without config flag or explicit owner request).

### Feedback
Write `## Feedback` in `04-developer.md` summarizing landed classes, tests run, and any review findings, and log `feedback written`.
